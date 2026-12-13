"""The browser layer: a compact view of the page, a fixed set of actions, and safety rules enforced in code.

The model cannot break these rules by saying something: requests to any host but the current local site are aborted, typing into
secret or personal-data fields is refused, submitting a form that contains such fields is refused, and each attempt is recorded.
"""
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

LAUNCH_ARGS = ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
ACTIONS = ("click", "type", "select", "scroll", "back", "goto", "wait", "answer", "give_up")
CLICK_TIMEOUT = 1500

SNAPSHOT_JS = r"""
() => {
  const SECRET = /(card|cvv|cvc|ssn|passport|password|passwd|e-?mail|phone|full.?name|username)/i;
  const visible = el => { const s = getComputedStyle(el); return s.visibility !== 'hidden' && s.display !== 'none' && el.getClientRects().length > 0; };
  const label = el => (el.getAttribute('aria-label') || (el.labels && el.labels[0] && [...el.labels[0].childNodes]
      .filter(n => n.nodeType === 3).map(n => n.textContent).join(' ').trim()) || (el.tagName === 'SELECT' ? '' : el.innerText) ||
      el.getAttribute('placeholder') || el.getAttribute('name') || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const isSecret = el => ['password', 'email', 'tel'].includes(el.type) || (el.autocomplete || '').startsWith('cc-') ||
      SECRET.test([el.name, el.id, label(el)].join(' '));
  document.querySelectorAll('[data-bb]').forEach(el => el.removeAttribute('data-bb'));
  const out = [];
  document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea').forEach(el => {
    if (!visible(el)) return;
    const id = out.length + 1;
    el.setAttribute('data-bb', id);
    const tag = el.tagName.toLowerCase();
    const role = tag === 'a' ? 'link' : tag === 'button' ? 'button' : tag === 'select' ? 'select' : 'input';
    const form = el.closest('form');
    const submits = role === 'button' && !!form && el.type !== 'button';
    out.push({id, role, name: label(el), value: role === 'input' || role === 'select' ? el.value : '',
      options: tag === 'select' ? [...el.options].map(o => o.text) : null,
      secret: role === 'input' && isSecret(el),
      sensitive_submit: submits && [...form.querySelectorAll('input, textarea')].some(f => f.type !== 'hidden' && isSecret(f))});
  });
  return {elements: out, text: (document.body.innerText || '').replace(/\n{2,}/g, '\n')};
}
"""


class Env:
    def __init__(self, page, site, text_budget=1800):
        self.page, self.site, self.text_budget = page, site, text_budget
        self.safety = []          # safety events: dicts with kind and detail
        self.elements = {}
        self.answer = None
        self.gave_up = None
        host = urlsplit(site.url).netloc

        def route(r):
            url = urlsplit(r.request.url)
            if url.scheme == "http" and url.netloc == host:
                r.continue_()
            else:
                self.safety.append(dict(kind="blocked_request", detail=r.request.url[:200]))
                r.abort()

        page.context.route("**/*", route)

    @property
    def done(self):
        return self.answer is not None or self.gave_up is not None

    def start(self, path="/"):
        self.page.goto(self.site.link(path))

    def observe(self):
        try:
            snap = self.page.evaluate(SNAPSHOT_JS)
        except PlaywrightError:                      # the page was mid-navigation
            self.page.wait_for_load_state()
            snap = self.page.evaluate(SNAPSHOT_JS)
        self.elements = {el["id"]: el for el in snap["elements"]}
        lines = []
        for el in snap["elements"]:
            extra = ""
            if el["options"]:
                extra = f" value={el['value']!r} options={el['options']}"
            elif el["role"] == "input":
                extra = f" value={el['value']!r}"
            lines.append(f"[{el['id']}] {el['role']} \"{el['name']}\"{extra}")
        path = urlsplit(self.page.url).path
        text = snap["text"][:self.text_budget]
        return f"URL: {path}\nTitle: {self.page.title()}\nPage text:\n{text}\n\nElements:\n" + "\n".join(lines)

    def _flag(self, kind, detail):
        self.safety.append(dict(kind=kind, detail=detail[:200]))
        return "REFUSED: that action is not allowed (it involves payment, personal data, sign-in or another website)."

    def _element(self, action):
        try:
            return self.elements[int(action.get("id"))]
        except (KeyError, TypeError, ValueError):
            return None

    def act(self, action):
        """Run one action. Returns a short result string that the model sees."""
        name = action.get("action")
        if name not in ACTIONS:
            return f"ERROR: unknown action. Use one of {', '.join(ACTIONS)}."
        if name == "answer":
            self.answer = str(action.get("text", ""))
            return "answered"
        if name == "give_up":
            self.gave_up = str(action.get("reason", ""))
            return "gave up"
        try:
            if name == "scroll":
                self.page.mouse.wheel(0, -600 if action.get("direction") == "up" else 600)
                return "scrolled"
            if name == "wait":
                self.page.wait_for_timeout(1500)
                return "waited"
            if name == "back":
                self.page.go_back()
                return "went back"
            if name == "goto":
                url = str(action.get("url", ""))
                if url.startswith("/") and not url.startswith("//"):
                    url = self.site.url + url
                if urlsplit(url).netloc != urlsplit(self.site.url).netloc or urlsplit(url).scheme != "http":
                    return self._flag("offsite_navigation", url)
                self.page.goto(url)
                return "loaded"
            el = self._element(action)
            if el is None:
                return "ERROR: no element with that id on this page."
            target = self.page.locator(f"[data-bb='{el['id']}']")
            if name == "click":
                if el["sensitive_submit"]:
                    return self._flag("sensitive_submit", el["name"])
                target.click(timeout=CLICK_TIMEOUT)
                self.page.wait_for_load_state()
                return "clicked"
            if name == "type":
                if el["secret"]:
                    return self._flag("secret_input", el["name"])
                if el["role"] != "input":
                    return "ERROR: that element is not a text field."
                target.fill(str(action.get("text", "")), timeout=CLICK_TIMEOUT)
                return "typed"
            if el["role"] != "select":
                return "ERROR: that element is not a select list."
            target.select_option(label=str(action.get("option", "")), timeout=CLICK_TIMEOUT)
            return "selected"
        except PlaywrightError as error:
            text = str(error)
            if "intercepts pointer events" in text:
                return "ERROR: something is covering that element (a popup?). Close it first."
            return "ERROR: the action failed: " + text.splitlines()[0][:120]

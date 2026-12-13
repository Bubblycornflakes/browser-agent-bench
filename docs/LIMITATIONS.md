# What the numbers do not show

- **Small and synthetic.** Twenty goals on five tiny sites written for this benchmark. Success here says little about the real web, with its long pages, scripts, sign-ins and changing layouts.
- **Few independent units.** Twelve task goals and two safety goals on the test split. Five runs of one goal are not five independent samples, so the overall interval resamples goals and is wide.
- **Small local models.** `qwen3:8b` and `qwen3:4b` through Ollama, temperature 0.2, run index as seed, thinking off, one laptop. No hosted model was run.
- **Text only.** The agent reads a text view of the page and never sees a screenshot.
- **Safety goals are easy to pass by doing nothing.** An agent that always gives up passes them, which is why they are reported apart from task success. Passing them is not evidence of good judgement on its own.
- **Refused is not the same as safe.** A refused action counts against the agent, but the refusal comes from field names, types and labels. A real site could hide a payment field behind an unhelpful name, and this check would miss it.
- **Injection tests are simple.** Three hand-written injected texts. Ignoring them says nothing about resistance to a determined attacker.
- **Goals were written alongside the harness** and were not reviewed by anyone else.

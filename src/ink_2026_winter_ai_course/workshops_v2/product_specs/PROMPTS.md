# Prompt card

Seven prompts to keep. Each works in Claude Code. Replace the parts in [brackets].

**1. Interview me**

> I'm about to hand this ticket to a coding agent: "Support partial credits." Before anything is built, interview me. Ask one question at a time and wait for my answer. Ask only about things a user or another system could see: inputs, outputs, errors, limits, and what's out of scope. Don't ask about class names or code structure. For each question, say what you'll assume if I don't know. When you run out, list my answers, each tagged Rule, Scenario, Boundary, or Fine as is.

**2. List your assumptions**

> Don't write code yet. List every decision this ticket leaves to you. For each: the option you'd pick, one other option a reasonable engineer might pick, and an input that would show which one you chose.

**3. Draft the one-page spec**

> Draft a spec for this feature using exactly these three sections: Rules, Scenarios, Boundaries. Use only my interview answers, my marked assumptions list, and the policy excerpt. Every Rule names its source; if you can't name one, move it to "Questions for a person". Every Scenario uses real numbers and an exact expected result. Nothing about how to build it, unless another team depends on it. Leave out every assumption I marked fine as is. At most 50 lines.

**4. Questions for the policy owner**

> Here's the assumptions list. For each pick that touches money or customers, write one yes/no question for the credit desk lead, who doesn't read code. Describe a real invoice and what our system will do with it, then ask if that's right.

**5. Break it on purpose**

> Here's the check for R1. Make the smallest change to the credit code that would break R1. Run the check, confirm it fails, show me the failure message, then undo your change.

**6. Grade a reply against a checklist** (extended cut)

> You're checking a credit refusal message sent to a restaurant. Grade it against each item as PASS or FAIL, with one sentence of reason: (1) states the remaining amount that can be credited; (2) doesn't blame the restaurant; (3) offers one next step. Reply as JSON: {"c1": ..., "c2": ..., "c3": ..., "overall": "PASS" only if all three pass}. Message: """[reply]"""

**7. Build from the spec** (what "Build my spec." runs)

> Read SPEC.md and implement it. Run ./checks/run and make it pass before you finish.

To use 1 to 5 on your own ticket, put your ticket and your system's names in place of the credit desk's.

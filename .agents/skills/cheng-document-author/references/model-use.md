# Using the authoring skill with a model

## High-capability agent

Install the entire `cheng-document-author` directory in the project's `.agents/skills/`. Invoke `$cheng-document-author` with a subject, constraints and the desired artifact. Let the agent inspect the relevant example and render the result. If it can see images, give it the target and the rendered sheet. Ask which contact, silhouette or timing differs and request a correction that preserves the rest.

For a chat model without repository access, build a self-contained prompt. The default profile includes both technical guides, the property table, a review checklist and a D file if you select an example. With `--messages` the output is a JSON array containing a system message and a user message for a chat client. Otherwise paste the printed text into a new conversation.

```sh
python scripts/prompt.py --example Crank "Draw a gold coupling rod between two ten-spoke wheels. One turn takes six seconds. Keep both pins on their spokes."
python scripts/prompt.py --example Wings --messages "Make a butterfly. The lower wings should move twice as fast as the upper wings."
```

## Local model such as Qwen

If the model has a short context, paste [the local system prompt](local-model.md), then one pertinent example and a short request. With the helper, run these from this skill directory.

```sh
python scripts/prompt.py --profile local --example Pines --output F "Give me three equally spaced pines. Keep the roots aligned."
python scripts/prompt.py --profile local --example Mill "Give the mill seven sails and one clockwise turn in five seconds."
python scripts/prompt.py --profile local --source examples/D_Mill.txt --output G "Keep the camera. Reverse the rotor. Use eight seconds per turn."
```

Use the model's normal chat template. If using Ollama, select an already installed model tag from `ollama list`. Set `MODEL` to that tag and pipe the plain prompt on a UTF-8 shell.

```sh
python scripts/prompt.py --profile local --example Mill "Give the mill seven sails and one turn in five seconds." | ollama run "$MODEL"
```

The builder only prints text. It never calls a model or runs its output. Use a low sampling temperature for format-sensitive edits if available. Model naming and supported context vary by installation. No particular model download is required by the skill.

**For unreliable output**, split the job. First request the still F only. Review it in the chosen camera. Save that F and request G with `--source F_Name.txt --output G`. Keep the names fixed. Return the failing observation and the current source for the next edit. For example, “The left rim is centered at +46. It should be −46. Keep both spoke centers and the camera unchanged.” For an F-only response, paste into the F editor. For a G-only response, paste into the G editor. Neither raw value should contain its label.

## Evaluate a change of model

Use the same tasks and the same camera. Start a fresh context for each. Keep model outputs, compare against the user's specification and record edits separately. Do not feed expected documents into the test.

| Request | Independent check |
| --- | --- |
| Seven sails turning once backwards in 8 seconds | Seven assemblies. At 2 s the change in rotor angle is −.25 turns. Tower unchanged |
| Double only the lower butterfly rhythm relative to the upper | Over one cycle upper d makes one excursion, lower makes two. Equal body size and color |
| Hold to lift the arm, then release | The pivot stays in place. The outer tip rises. The light turns green and returns to red |
| Move the train's rod and have the aircraft follow | Relative pin distances stay constant. The aircraft stays behind. The train's plume should still move |

A successful prompt build, a model's proposed text, a loaded document and a correct animation are separate observations. Keep the final native document together with the review sheet and any unverified details.

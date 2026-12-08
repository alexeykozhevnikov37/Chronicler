# Chronicler

A Python app that simulates an imaginary world through time with language models and stores it in a git repository.

## Where things are
- `docs/specs/chronicler-v10.md`: the specification. It is the source of truth; read the sections a task touches before changing anything. `docs/specs/UI-spec.txt` is the user's original note on the desktop app; v10 §17 supersedes it.
- `docs/superpowers/plans/`: implementation plans. Follow the current plan's interfaces and names.
- `prompts/`: system prompts of the in-app agents. An explore call and a preflight call have prompts of their own (`Domain-explore-prompt.md`, `Continuity-preflight-prompt.md`), which replace the role's system prompt.
- `chronicler/`: the app. `tests/`: its tests.

## Rules
- The application does in code whatever code can do; it calls an agent only for judgment.
- Every numeric limit lives in `chronicler/config.py` (`Limits`). No literal caps elsewhere.
- Only `chronicler/gitops.py` runs git.
- Dates are `Y-MM-DD`, for example `431-06-12`.
- Paths inside a world are POSIX-style and relative to the world folder, on every platform.
- Text files are UTF-8, use `\n` and end with a newline.
- A change of behavior edits the spec section it touches in the same commit.
- Run the tests with `python -m pytest tests -q`. UI tests run offscreen and need no display.
- Navigate the codebase only using Serena tools. Don't use Grep or Read for that. If Serena is not activated, immediately escalate it to the user.
- If you are about to use Grep or Read for code-related tasks. Can it be done with Serena tools? If so, use Serena tool. If not, use something else.
- Write a new text in CLAUDE.md only if it is useful for the majority of tasks in the project.

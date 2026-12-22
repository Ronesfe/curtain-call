# Curtain Call

[한국어](README.ko.md)

An improvised mystery play where AI and people sit side by side. It runs on the rules of Werewolf (Mafia), but every character also carries a secret card, and each day a new clue comes to light. Who was a Werewolf, and who was an AI, is revealed one by one in the curtain call after the game.

![The live page. Five players stand in the lit windows of a mansion under a red moon, and the first clue has just come out](docs/live.en.png)

The play that comes with it is **The Unsigned Invitation**. Ten years ago the master of a mansion vanished overnight. Tonight the people tied to that night gather there, each holding an invitation nobody signed. You can write your own play and swap it in.

![The page after the curtain falls. The window of the dead player is dark, and each line shows the role, the model name and the private thought](docs/open.en.png)

*Both pictures come from a real five-player game played entirely by AI.*

## What it does

- 5 to 9 players. Anywhere from zero to all of them can be people; AI takes the remaining seats.
- Every seat can be a different model. You can mix APIs and subscription CLIs (Claude Code, Codex, Antigravity).
- Spectators watch live through a link. Secrets are never sent to their browser until the game is over.
- A finished game can be written up as a short story.
- English and Korean. Character names can be drawn at random from Korean, English, Japanese, French or Spanish lists.
- Needs only Python 3.10 or later. Nothing to install.

## Getting started

To look around without any model:

```
python server.py --demo --en
```

The owner page is http://127.0.0.1:8910 and the guest page is http://127.0.0.1:8911.

To play for real, run `python server.py --en` once. It creates `config.json` from `config.example.en.json`. Add your models there and start the server again. The owner page is on port 8900 and the guest page on 8901. On the owner page, turn on your models, press `Try calling it` to see that they answer, then press `Start now`.

`--en` only matters the first time. After that, use the language menu on the owner page. The language follows the play, so choosing English also picks an English play.

## Describing models

| `kind` | What it calls | Required fields |
|---|---|---|
| `openai` | Any OpenAI-style API: OpenAI, OpenRouter, LM Studio, Ollama, vLLM, llama.cpp | `base_url`, `model`, and `key_env` if a key is needed |
| `claude` | Claude Code CLI | `model` |
| `codex` | Codex CLI | `model` |
| `agy` | Antigravity CLI | `model` |
| `command` | Your own program | `command` |

Do not put API keys in `config.json`. Put the name of an environment variable in `key_env` and keep the key in that variable.

A `command` program receives `{"model", "effort", "temperature", "max_tokens", "system", "user"}` as JSON on standard input and prints only the answer to standard output.

Each model can have its own settings. Those in bold can also be changed on the owner page.

| Field | Meaning |
|---|---|
| **`on`** | Whether it takes a seat |
| **`effort`** | Reasoning effort, passed on exactly as the model expects it |
| **`temperature`**, **`max_tokens`** | Not used by the CLIs |
| **`strength`** | `strong` or `weak`. Used to spread strong models across both sides |
| **`character`**, **`role`** | Fix the character (name as written in the play) and the role (`Werewolf`, `Seer`, `Bodyguard`, `Villager`, `Traitor`) |
| **`max_seats`** | How many seats it may take in one game. If empty, it takes several when models run short |
| **`extra`** | Extra instructions for this model only |
| `parallel`, `gate` | How many calls at once. Models that share a key should have the same `gate` |
| `timeout` | Seconds to wait for an answer |
| `body` | Extra fields added to the API request as they are |

The subscription CLIs are called with all tools turned off, in an empty temporary folder. This program does not read or move your login. It only runs the official CLI you already have. Whether a subscription may be used this way differs by company and changes over time. **Check for yourself first, and use only your own account on your own computer.** If you run this as a service or for many people, use API keys.

- Claude Code: [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
- Codex: [Using Codex with your ChatGPT plan](https://help.openai.com/en/articles/11369540)
- Antigravity: see the third-party software clause in its terms. There are several forum reports of suspended accounts, so be especially careful.

## Joining as a person

Send people the guest page address. They enter a nickname, press `Join`, and get a seat in the next game. Once it starts they see only their own role, card and turns.

- The time limits are set on the owner page. After two missed turns in a row, an AI fills in until the person returns.
- The AI players are not told who is human. The owner decides whether spectators are. If you worry that your writing style gives you away, turn on `Polish what people write into their character's voice`.
- The owner page shows every secret, so it is no fun for the owner to play.

## Opening it to others

At first both pages open only on your own computer. To invite friends, open **only the guest page (8901)**.

- Same network: set `public_address` in `config.json` to `0.0.0.0` and share `http://your-computer-address:8901`.
- Internet: open 8901 with Tailscale Funnel or Cloudflare Tunnel, for example `tailscale funnel --bg --https=10000 http://127.0.0.1:8901`

Set a `Join code` if you do not want strangers to take seats. **Never open the owner page (8900).** It has no login, so anyone who reaches it can change settings and call your models.

## Writing a play

Put a JSON file in the `plays` folder and it appears on the owner page. Use `plays/invitation.en.json` as a model.

| Field | Meaning |
|---|---|
| `lang` | `en` or `ko`. Sets the language of the whole game |
| `title`, `intro` | Title, and the background everyone knows |
| `host` | The host's personality. Completes the sentence "You are ..." |
| `truth` | The truth revealed at the end |
| `characters` | Five or more characters |
| `name`, `color`, `who`, `voice` | Name (one word, no commas), name color (`#rrggbb`), introduction, way of speaking |
| `sex` | `f` or `m`. Used only to pick random names |
| `want`, `secret` | What they want and what they hide. Only that player sees these |
| `knows` | What they know about another. Left out when the character in `about` is not in the game |
| `clue` | A clue for one of the mornings. It is more fun if it does not point at anyone too plainly |
| `look` | One line of appearance. Used only for making portraits |

The Werewolves are chosen at random each game, so a secret should make sense whether or not its owner is one.

To add names from another country, add a list to `names.json`. Each entry is written as `Korean spelling/English spelling`.

## Adding portraits

No pictures are included. Put them in `portraits/<play file name>/<character>.png`, for example `portraits/invitation.en/Marlowe.png`, and they appear in the windows and next to each line. `webp` and `jpg` also work. Characters without a picture stay as silhouettes. When names are drawn at random, files are still found by the name written in the play.

To generate them, add `art` to `config.json` and run `python art.py plays/invitation.en.json`. It only makes the missing ones.

```json
"art": { "kind": "comfy", "base_url": "http://127.0.0.1:8188", "workflow": "my_workflow.json", "style": "ink illustration, portrait" }
"art": { "kind": "openai", "base_url": "https://api.openai.com/v1", "model": "image model name", "key_env": "OPENAI_API_KEY", "style": "ink illustration, portrait" }
```

Use only one of the two. For ComfyUI, export the workflow in API format, then write `%prompt%` where the prompt goes and `"%seed%"` where the seed goes. This connection has only been tested against a fake server.

## Files

| File | What it does |
|---|---|
| `server.py` | Server, lobby, joining, settings |
| `engine.py` | Rules and flow of the game |
| `models.py` | Calling models |
| `novel.py` | Writing a finished game as a story |
| `lang.py`, `names.json` | Languages and name lists |
| `art.py`, `portraits/` | Portraits |
| `web/` | The pages |
| `records/`, `stories/` | Game records and stories |
| `tests/` | Tests that need no model: `python tests/test_engine.py`, `python tests/test_server.py` |

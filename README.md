# OpenAlchemy for ComfyUI

Run image and video models on the [OpenAlchemy](https://openalchemy.io) Grid from your ComfyUI workflows. The model runs on
the Grid, so it needs no local GPU memory and no model download.

## Nodes

| Node | What it does |
|---|---|
| **OpenAlchemy Image** | Draws a picture from a prompt, or edits from up to 4 connected pictures |
| **OpenAlchemy Image to Video** | Makes a clip from a first frame, with an optional last frame and soundtrack |

Results are ordinary `IMAGE` and `VIDEO` outputs. Stopping a run in ComfyUI cancels the job on the Grid.

## Install

Clone this repository into `ComfyUI/custom_nodes` and restart ComfyUI. There is nothing else to install.

## Sign in

An OpenAlchemy account with Grid access is required. Click **OpenAlchemy** in the top bar; the dialog leads you through it:

1. [Create an account](https://grid.openalchemy.io/signup) or [log in](https://grid.openalchemy.io/login).
2. Create a key on the [API keys page](https://grid.openalchemy.io/api-keys).
3. Paste it into the dialog.

## Credits

Every run uses credits from your account; the node shows the amount. See
[pricing](https://openalchemy.io/pricing) and [your balance](https://grid.openalchemy.io/billing). The seed is fixed by
default, so an unchanged node is not run, or charged, again. Setting it to randomize spends credits on every run.

## Your account and privacy

- Your key is stored on the ComfyUI machine in `user/__openalchemy/account.json`. It is never written to workflows or
  to the metadata of saved pictures. **Sign out** deletes it from this machine; revoke it on
  the API keys page.
- Anyone who can open your ComfyUI can run these nodes on your account. Do not expose it to a network you do not trust.
- Prompts and connected pictures, frames and audio are sent to OpenAlchemy and processed on Grid machines.

## Develop

```sh
python -m unittest discover tests   # needs aiohttp; uses a fake server, spends nothing
```

## License

[Apache License 2.0](LICENSE).

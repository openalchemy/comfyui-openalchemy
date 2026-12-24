<p align="center">
  <a href="https://openalchemy.io"><img src="docs/logo.png" alt="OpenAlchemy" width="96"></a>
</p>

<h1 align="center">OpenAlchemy for ComfyUI</h1>

Run image and video models on the [OpenAlchemy](https://openalchemy.io) Grid from your ComfyUI workflows. The model runs on
the Grid, so it needs no local GPU memory and no model download.

<p align="center">
  <a href="https://openalchemy.io"><img src="docs/demo.gif" alt="Midnight Radio, a clip made on OpenAlchemy" width="720"></a>
  <br>
  <sub><i>Midnight Radio</i>, made on OpenAlchemy. See more on <a href="https://openalchemy.io">openalchemy.io</a>.</sub>
</p>

## Nodes

| Node | What it does |
|---|---|
| **OpenAlchemy Image** | Draws a picture from a prompt, or edits from up to 4 connected pictures; takes a LoRA by name |
| **OpenAlchemy Image to Video** | Makes a clip from a first frame, with an optional last frame and soundtrack |
| **OpenAlchemy Reference to Video** | Makes a clip with the characters and places of up to 4 pictures |

Results are ordinary `IMAGE` and `VIDEO` outputs. Stopping a run in ComfyUI cancels the job on the Grid.

## Workflows

Click **OpenAlchemy** in the top bar and pick one, then **Run**. They need no files of your own and no model download. They
are also in ComfyUI's **Templates**, under Extensions.

| Workflow | Models |
|---|---|
| Kanaoka 2.3 Text to Image | `kanaoka-2.3` |
| Kanaoka 2.3 Anime with LoRA | `kanaoka-2.3-anime` with `gpt-anime` |
| Kanaoka 2.1 Edit Image | `kanaoka-2.1` |
| Kantoku 3 Max Image to Video | `kantoku-3-max-i2v` |
| Kantoku 3 Max Reference to Video | `kantoku-3-max-ref` |

Workflows made of ComfyUI's own loader and sampler nodes still run on your machine, not on the Grid.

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

This plugin only sends jobs to the Grid; it does not connect your GPU to the Grid. To earn credits with your own GPU,
[download OpenAlchemy Studio](https://openalchemy.io/download) and join the Grid from there.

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

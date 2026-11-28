# BoxLo for Home Assistant

Find anything in your boxes by name, and the box it's in lights up on the shelf.
This is the official [BoxLo](https://boxlo.co.uk) integration for Home Assistant, made by MagicBoxes.

## What you get

- **Every box as a light.** Turn one on and that box lights up on your shelf, in any colour, steady or flashing. Turn it off to clear it.
- **Ask Assist.** "Where are my socks?", "Find my drill", "Which box is my tent in?" lights the box and tells you where it is. "Add spare fuses to box 4" packs by voice.
- **Actions for automations.** `boxlo.find` (lights the box for an item and returns where it is), `boxlo.clear` and `boxlo.add_item`.
- **One device per BoxLo shelf node**, in its BoxLo area, with an Identify button and an Online sensor.
- **Instant.** Changes arrive over a live connection, so a box lit from My Boxes, Alexa or Home Assistant shows straight away everywhere.
- **Works with the internet down.** If BoxLo can't be reached, Home Assistant talks to your devices straight over your own network: light and clear boxes, Identify, and find items from the last saved copy. Needs BoxLo firmware 8.1.0 or later (devices update themselves). Every local message is signed with that device's own key, so nothing else on your network can fake one.

Free on every BoxLo plan.

## Install

You need a BoxLo account with at least one device set up: [boxlo.co.uk](https://boxlo.co.uk).

### With HACS (recommended)

1. In HACS, open the menu (three dots, top right) and choose **Custom repositories**.
2. Add `https://github.com/MagicBoxes/boxlo-homeassistant` with type **Integration**.
3. Find **BoxLo** in HACS, download it, and restart Home Assistant.

### By hand

Copy the `custom_components/boxlo` folder into your Home Assistant `config/custom_components` folder and restart Home Assistant.

## Set up

1. In **My Boxes** on [boxlo.co.uk](https://boxlo.co.uk/dashboard/), go to **Account**, then **Connect Home Assistant**, and make a key. Copy it.
2. In Home Assistant, go to **Settings**, **Devices and services**, **Add integration**, and choose **BoxLo**.
3. Paste the key. Your devices and boxes appear straight away.

The integration installs its Assist sentences (`custom_sentences/en/boxlo.yaml`) by itself. They all need "my" (for example "where is **my** drill") so questions about people still go to Home Assistant.

## Your key

A key only lets Home Assistant find, light and clear boxes, add items and identify devices for your own account. It can't see or change your account, plan or password. You can remove it at any time in My Boxes, and Home Assistant will ask for a new one.

## Help

- Set-up guide: [boxlo.co.uk/home-assistant](https://boxlo.co.uk/home-assistant/)
- Questions: [hello@magicboxes.co.uk](mailto:hello@magicboxes.co.uk)
- Bugs and ideas: [GitHub issues](https://github.com/MagicBoxes/boxlo-homeassistant/issues)

## Licence

Apache License 2.0. See `LICENSE` and `NOTICE`. The BoxLo name and logo are not licensed for reuse.
Use of the BoxLo service is covered by the [BoxLo terms](https://boxlo.co.uk/terms/).

<div align="center">

<img src="docs/images/banniere_en.png" alt="Argoveil. The star map of everything you learn from videos." width="100%">

[Français](README.md) | English

### Find the exact tip from a video, its proof on the web and the minute it is shown.

Free, open source (GPL-3.0), no account, on your PC.

**[Download (Windows)](../../releases/latest)** · [How it works](#how-it-works) · [Install](#install) · [Your data](#your-data) · [Discuss](../../discussions)

</div>

## One question, one star, one proof

<img src="docs/images/constellation.png" alt="The base seen as a sky: one constellation per topic, one star per piece of information, and on the right the chosen one with a button to watch the right moment of the video" width="100%">

*Each star is a piece of information taken from a video. Its colour and shape say whether it is verified. (Sample base; the app is available in English and French.)*

Argoveil watches videos for you (sound, images, on-screen text), picks out the useful information, compares it with web pages and files it in your base. Type a few words: it gives you the tip, the sentence that proves it and a button that opens the video at the right minute.

<img src="docs/images/recherche.png" alt="A search shows the information found, with its status, its proof and the minute of the video" width="100%">

## How it works

<img src="docs/images/etapes.svg" alt="1. It watches the video. 2. It picks out what matters for your topics. 3. It checks against a web page. 4. It files a star in your base." width="100%">

**You write your topics, in your own words.** Cooking, gardening, video editing… It searches, sorts and checks only for them. It works with its window open, or minimized near the clock, and pauses when you start a game.

| Status | What it means |
|---|---|
| ✔ **Verified** | Confirmed by an official source, or by two different recognised sources |
| ◉ **Likely** | A single source, not official |
| ▶ **Shown in video** | The action is seen on screen, to try yourself |
| ▲ **Conflicting** | Two serious sources contradict each other |
| ○ **Not verified** | Nothing solid found, or just an opinion |

> [!IMPORTANT]
> **It checks, but it can be wrong.** “Verified” means sources were found and are shown, not that it is certain. Open the proof before relying on it. For an emergency, health or legal matters, see a professional.

## Ask it a question

<img src="docs/images/accueil.png" alt="The home page: a large search bar under the dome, the current work and the numbers of your base" width="100%">

If your base does not know, Argoveil offers to search. It reads several pages, compares them, and asks you up to three questions only if your answer changes its choice. You get an answer, the other solutions and the sources to open.

## Connect your AI

Claude, Codex, Cursor or another AI can read your base before answering, and cite the source. You copy a message, paste it into your AI, and it is connected. It never modifies your base.

<details>
<summary>See how to connect your AI (Settings, “Connect my AI”)</summary>

<img src="docs/images/mon-ia.png" alt="Connect my AI: pick your AI, copy a message, paste it" width="100%">

</details>

## Install

1. Open the [releases page](../../releases/latest), download `Argoveil-x.y.z.exe` and double-click it.
2. If Windows shows a warning: **More info**, then **Run anyway**. It appears because the program is not signed; check that the file comes from this page.
3. Argoveil looks at your PC, suggests the version that suits it, then asks for your topics.

| | Full version | Light version |
|---|---|---|
| What it does | Watches videos, searches, checks | Searches and checks, without watching videos |
| System | Windows 11 | Windows 11 |
| Graphics card | NVIDIA, at least 6 GB, 8 GB recommended; or AMD, at least 8 GB (new, slower) | Not needed |
| To download | 11 to 18 GB (keep 25 GB free) | 1.3 to 3.8 GB |

With a ChatGPT subscription and the Codex app, you can also let ChatGPT watch the videos, even in the light version, within the limit you choose. No Mac or Linux version yet.

**Trial version:** it may still have flaws. A Windows or antivirus screen scares you? See the [installation help](docs/AIDE_INSTALLATION.en.md).

**Updates:** Argoveil tells you and installs them in one click ([changelog](CHANGELOG.en.md)).

**Uninstall:** from Windows; it asks whether it should also delete the video engine.

## Your data

**What stays with you:** your base, your topics, your questions, and the documents you add (Word, Excel, PowerPoint, PDF, text).

**What goes online:**
- To check a piece of information, its text is sent to a public search engine (Keenable, and TinyFish if you add its key). In **Get advice**, these are searches drawn from your question: do not put a name or address in it.
- To find videos, a few keywords go to YouTube and to that search engine.
- If you choose ChatGPT or connect an **online AI**, it receives what you give it to process.

**The shared base, only if you choose it:**
- **Keep it at home**: nothing is shared, and you do not read the shared base.
- **Shared base**: your verified facts are shared automatically with the public page that proves them (and their original link if it comes from a known site such as YouTube), your PC helps check other people’s, and you benefit from theirs. Your documents, topics and questions never go there. In Settings, you can see the facts that were sent and change your mind. Your PC also reports its version, whether it is helping or why it is waiting, and the type of problem if there is one. It also sends its work times, its stalls, how many videos it could not analyze, its errors (their type and place in the code, never their text) and the kind of PC (graphics card, memory, chosen AI): a box in Settings, ticked at first, lets you refuse.

## An idea, a question?

- **Chat, suggest an idea, ask for help**: the [Discussions](../../discussions), in English or French.
- **Something does not work**: in Argoveil, **Settings**, **Report a problem** (no account needed), or an [issue](../../issues/new/choose).
- **A security flaw**: privately, as explained in [SECURITY.md](SECURITY.md) (in French).

## Where we are

Argoveil is usable, and changes often. In progress: more accurate checking, and small PCs that help more.

[Roadmap](docs/FEUILLE_DE_ROUTE.md) (in French) · [Technical overview](docs/TECHNIQUE.md) (in French) · [Support the project](docs/SOUTENIR.en.md)

<div align="center">

**The name**: Argos, the hundred-eyed giant of Greek mythology, and *veille* (French for watch).

[GPL-3.0](LICENSE) license: you can use, modify and share Argoveil; a modified version that you share keeps this license, with its code.<br>
Parts coming from other projects are listed in [LICENCES_TIERCES.md](LICENCES_TIERCES.md).

</div>

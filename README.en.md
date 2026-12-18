<div align="center">

<img src="docs/images/logo.png" alt="Argoveil logo: a small observatory, a screen and four stars" width="96">

# Argoveil

[Français](README.md) | English

### It watches your video tutorials, looks for proof on the web, and files everything on your PC.

**Free · Open source (GPL-3.0) · No account**

**[Download (Windows)](../../releases/latest)** · **[Requirements](#-requirements)** · **[How it works](#-how-it-works)** · **[Your data](#-your-data)** · **[Try it](#-try-it)**

<br>

<img src="docs/images/accueil.jpg" alt="An observatory at night: points of light leave a screen and form constellations" width="640">

</div>

**What is it?** A Windows program that watches videos (sound, images, on-screen text), picks out the useful information, compares it with web pages, then files it in a searchable base.

**Who is it for?** People who learn from videos and want to find a tip, its source and the exact minute, without watching everything again. Also for plugging a knowledge base into your AI (Claude, Codex, Cursor).

**What you get:** each piece of information is kept with its source, the minute it is said and the sentence that shows it. It works while you do something else, and pauses when you start a game.

> [!NOTE]
> **Trial version.** It may still have flaws. The program is not signed: Windows shows a warning ([explanation](docs/AIDE_INSTALLATION.en.md)).

> [!IMPORTANT]
> **It checks, but it can be wrong.** The AI that reads the videos and the one that compares the pages can make mistakes. Statuses are a help, not a guarantee: open the proof and the source before relying on them. For an emergency, health or legal matters, see a professional.

<!-- screenshot to add: search result (information, status, proof, link to the video minute) or short GIF -->

<br>

## 💻 Requirements

| You need | |
|---|---|
| System | Windows 11 |
| Graphics card | NVIDIA, at least 6 GB of memory, 8 GB or more recommended |
| Video engine | 11 to 18 GB to download (17 to 24 GB once installed); keep at least 25 GB free |

No NVIDIA card, a Mac or Linux: Argoveil will not work for now.

## 🌐 What goes online

Argoveil runs on your PC, but **some searches use the internet**:

- To check a piece of information, its text is sent to a public search engine (Keenable). In **Ask**, these are searches drawn from your question: do not put a name or address in it.
- The **shared base** (facts checked by other people) is optional. You receive it without sending anything of yours. To share to it, you need an invitation, and you approve each fact before it is sent.
- If you connect an **online AI**, it receives your question and the facts found.

More details below: [Your data](#-your-data).

<br>

## 🔭 How it works

<img src="docs/images/etapes.svg" alt="1. It watches the video. 2. It picks out what matters for your topics. 3. It checks against a web page. 4. It files a star in your base." width="800">

**You write your topics, in your own words.** Cooking, gardening, video editing… It searches, sorts and checks only for them. You can put one first, or pause it.

<img src="docs/images/mes-sujets.png" alt="The My topics page: a topic, what you want to achieve, its order and the news to follow" width="800">

Each piece of information says how reliable it is:

| Status | What it means |
|---|---|
| ✔ **Verified** | Confirmed by an official source, or by two different recognised sources |
| ◉ **Likely** | A single source, not official |
| ▶ **Shown in video** | The action is seen on screen, to try yourself |
| ▲ **Conflicting** | Two serious sources contradict each other |
| ○ **Not verified** | Nothing solid found, or just an opinion |

“Verified” means sources were found and are shown, not that it is certain.

## 🌌 Your knowledge becomes a sky

<img src="docs/images/constellation.png" alt="The base seen as a sky: the list of topics on the left, one star per piece of information, one colour per topic" width="800">

*Each star is a piece of information, each colour a topic. (Sample base.)*

Type a few words: the stars that talk about it light up. Click one to read the information, its proof, and open the video at the right moment (YouTube).

<img src="docs/images/recherche.png" alt="A search shows the information found, with its status and proof" width="800">

## 💬 Ask it a question

In **Ask**, you write a question about any subject. It reads several pages, compares them, and asks you up to three questions only if your answer changes its choice. You get an answer, the other solutions, and the sources to open in one click. It takes one to three minutes.

## 🤖 Your AI uses it

<img src="docs/images/mon-ia.png" alt="The My AI page: pick your AI, copy a message, paste it" width="800">

You copy a message, paste it into your AI, and it is connected. It searches your base before answering and cites the source. If the base does not know, it can ask Argoveil to learn, if you agree. It can never modify your base, and you can stop a request.

<br>

## 🔒 Your data

- Your base (information, sources, proof), your topics, your videos and your questions stay on your computer. No account, no key.
- The files you add (Word, Excel, PowerPoint, PDF, text, 10 MB at most) are read by the AI on your PC and stay with you.
- In **My topics**, you choose: **My base + the shared base**, or **My base only** (Argoveil then does not contact the shared base).
- If you share to the shared base, only the fact, its video and its source are sent. Your searches, questions, documents and topics never go there.

<br>

## 🚀 Try it

1. Open the [releases page](../../releases/latest), download the `.exe` file (for example `Argoveil-x.y.z.exe`) and double-click it.
2. If Windows shows a warning: **More info**, then **Run anyway**. It appears because the program is not signed; check that the file comes from this page.
3. Argoveil opens, explains everything, then offers to install the video engine. It picks the AI suited to your card.
4. Write your topics. You're off.

On first start, Argoveil asks you to choose your language, Français or English; you can change it later in Settings.

A Windows or antivirus screen scares you? See the [installation help](docs/AIDE_INSTALLATION.en.md). Connection lost during the download? It picks up where it left off.

**Uninstall:** uninstall Argoveil from Windows; it asks whether it should also delete the video engine.

**Updates:** Argoveil looks for a new version by itself and offers to install it in one click. See the [changelog](CHANGELOG.md) (in French).

## 🗺️ Where we are

- [x] Video analysis, sorting, checking, search, pause during games
- [x] Automatic choice of the AI suited to your machine
- [x] Knowledge sky and search, by words and by meaning
- [x] Your AI reads the base and can ask for a search
- [x] Questions on any subject
- [x] Topics set first or paused, news of the day
- [x] A single installer, one-click updates
- [x] Shared base by invitation, with facts re-checked by other people
- [ ] Shared base open to everyone
- [ ] Light version for small PCs without a graphics card

[Roadmap](docs/FEUILLE_DE_ROUTE.md) (in French) · [Technical overview](docs/TECHNIQUE.md) (in French) · [The read-only site](site/README.md)

## 💛 Support the project

Argoveil is free and made by one person. Donations are not open yet: they will pay to host the shared base and to sign the program. Nobody will get a reserved feature. [Details](docs/SOUTENIR.en.md).

<br>

<div align="center">

**The name**: Argos, the hundred-eyed giant of Greek mythology, and *veille* (French for watch).

License: [GPL-3.0](LICENSE). You can use, modify and share Argoveil; a modified version that you share must stay under this same license, with its code.<br>
Parts coming from other projects are listed in [LICENCES_TIERCES.md](LICENCES_TIERCES.md).

</div>

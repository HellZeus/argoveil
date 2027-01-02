# Changelog

[Français](CHANGELOG.md) | English

The most recent version is at the top. The installer is on the [releases](../../releases) page.

## 0.9.89 — 2027-01-02

- **More facts accepted from official documentation.** Part of Autodesk’s help (Maya, 3ds Max…) now counts as a publisher’s documentation. An answer placed under a simple trouble question, such as “Why can’t I record?”, is no longer set aside because of the “can’t” in the title. An item in a list introduced by “Do not do this:”, or a sentence under a title such as “How not to…?”, is no longer set aside: those words are kept in front of the fact, for example “Do not do this: open every port”. If you take part in the shared base and already had the sentence alone, the screen shows the complete version instead; nothing is deleted on your side.
- **A clearer name under “Waiting for their turn”.** “Old facts to search again” becomes “Facts to search again”: they are often recent facts. This line counts unproven facts from topics you do not follow and old facts to reread; “Facts to search deeper” counts those from topics you follow. Only the name changes.
- **Searches and translations now come before the next video.** Argoveil analyzes one video, then finishes the waiting searches and translations before starting another, except for second searches (see below). Until now, facts to search again and translations moved forward by only one batch between two groups of videos, and they piled up. A video you just pasted therefore waits too, as do those from accounts you follow. After the update, it first finishes what is already waiting: if there is a lot, the next video can wait for hours, sometimes more than a day. Videos do not stay stuck, though. A search or translation that fails is tried again later or set aside. If web search is overloaded, searches resume an hour later and everything else continues. Facts handed to your other machines are not waited for. If the ChatGPT quota set aside for searches runs out, videos continue. If a topic is set to “First”, facts from other topics wait until the videos are done, as before.
- **The second search now comes last.** A fact that was hard to prove got two searches in a row. The second one rarely succeeds: about 1 time in 100 on one PC tracked over four days. Because it ran so often, it still accounted for more than a third of the facts proved by these two searches. It now waits until there is nothing else to do: no video, and no work for the shared base. First searches move faster and nothing is abandoned, but that evidence will arrive later, and rarely if your PC always has work. “Waiting for their turn” counts these second searches on a separate line. A fact handed to another of your machines still gets both in a row.

## 0.9.88 — 2027-01-01

- **Fewer duplicate facts.** Argoveil sometimes reads the same page again for another topic, and the same sentence then entered your base a second time. A sentence that is already verified is now recognised, even with the program’s name in front. The shared base does the same for a long sentence repeated in one program’s documentation. Nothing is deleted from your base: duplicates already there stay.
- **The program’s name is written more often.** When a PC with no topic reads official documentation, about half the facts did not say which program they were about. When the page gives it, its name now comes first: “FFmpeg: The window size…”.
- **Fewer off-topic answers.** With search by meaning, facts too far from your question are removed from the home page answer, a few seconds after Enter, and from the answers given to your AI. If no fact fits, Argoveil says so instead of filling the list. The base tab still shows everything.
- **Fewer translations refused by mistake.** The check for words to keep sometimes took a piece of a sentence, such as “(ren)” or “note: this”, for something to type, and refused a correct translation. These cases now pass.

## 0.9.87 — 2027-01-01

- **Words you have to type stay in English in translations.** A French translation could change the name of a setting: “model: haiku” became “modèle : haiku”, and copying it did not work. The AI now gets the list of words to keep, and a translation that loses one is refused. About 1 shared translation in 100 is affected: they are dropped and the AI does them again; if it still gets one wrong, the sentence stays in English. A round number such as “1,000” is now written “1 000” in French. Only forms that are easy to recognise are checked; the original sentence always stays visible.
- **“To verify” says what has already been searched.** Argoveil could show “Nothing to do” while thousands of facts remained in “To verify”. The screen now tells how many have already been searched or set aside without enough proof, and how many are still waiting for a search.
- **With an AMD card, video analysis uses less memory (RAM).** The engine that reads images set aside nearly 5 GB at startup for a very large image it never reads: it no longer does. The part that lines words up with the sound now handles one passage at a time, with the same words and the same times in our test, and gives its memory back before the images are read. On a 32 GB PC shared with a game server, memory could run out and some videos failed.
- **Results appear while you type.** On the home page and in “Knowledge”, the facts that contain your words show up from the third letter, after a short pause in your typing. This first search goes by words, without starting the AI. Press Enter or “Search” to search by meaning too, as before.
- **Facts with clearer titles.** When a PC with no topic read official documentation, the fact started with an English search and a site address (“Colour, shading and light · docs.krita.org”). New facts no longer do; the old ones do not change.

## 0.9.86 — 2026-12-28

- **A PC with no topic helps fill the nearly empty categories.** It looks at where the shared base has the fewest verified facts (today drawing, music and video), then reads the official documentation for those fields. The documentation of four free programs is added for this: Kdenlive, Audacity, Ardour and Krita. It does this every other turn: your videos and the rest move forward in between. If you have chosen topics, nothing changes. Cooking still has to wait: no cooking site is among the trusted sources.
- **The shared base moves further each turn.** Your PC now checks up to 10 facts each turn instead of 5: on one measured PC, getting the AI ready and exchanging took longer than the checks. A PC without a graphics card using the small Qwen stays at 5.
- **Exchanges continue while you work in Blender.** When Blender or another known 3D, editing or drawing program takes the graphics card, Argoveil still sends your proven facts and receives the others’, every ten minutes at most, without starting the AI. During a game or in full screen, everything stops as before. The light version is not affected.
- **A sentence from the official documentation is enough proof.** Until now, the server often waited for a second proof on another site, which almost never exists for such sentences: facts stayed stuck and PCs checked them again for nothing. The server reads the page itself and refuses a sentence that was cut. One PC is then enough, with no second check. This covers a fixed list of documentation written by the software’s publisher, never wikis or GitHub.
- **Your PC knows what the fact it checks is about.** A sentence like “add a timeout” now comes with the title of its page, so your PC searches in the right place.

## 0.9.85 — 2026-12-28

- **Translated documentation is no longer read twice.** When a page also exists in English, Argoveil now reads the English version. Before, the same page could be read in French and again in English, and checked twice. Facts already there are not removed, and a link you give yourself is still read.
- **French translations of shared facts are now shared.** Each PC used to translate the same sentences on its own, and a PC set to “ChatGPT only” translated none. When a verified sentence has already been translated, the French now comes with the shared base, and the original stays visible. The others arrive in English; your PC translates them if it has the local model. A translation that changes a number or a command is refused.
- **A video refused “as a robot” is retried once.** At least 6 hours later, Argoveil puts it back at the end of the queue, one video at a time. If it fails again, it stays in the failures.
- **A very slow page no longer blocks fact-checking.** A site that sent its page drop by drop could hold Argoveil up for a very long time. If the download takes more than 90 seconds, the page is given up. And if a task stays stuck for 40 minutes, Argoveil notes the exact spot in its error log, so it can be fixed.
- **The shared base no longer accepts code on its own.** A command line with no explanation, or table cells with no sentence, meant nothing once taken out of their page. The server now refuses them; it may also turn away a few good but very short facts. Facts already there stay.
- **New shared facts say what they are about.** When the page has headings, the server takes the heading of the quoted section, with the page title. The text of the fact does not change.

## 0.9.84 — 2026-12-28

- **Clearer subtopics in the sky.** If your PC has a graphics card and the local model, Argoveil sorts facts into subtopics shipped with it, such as “Redstone and mechanisms”, instead of grouping them by likeness. A category switches once most of its facts are sorted. The shared base benefits as its facts get sorted. The AI can pick the wrong subtopic for some facts, and the first sorting can take several minutes.
- **The shared base can now be searched by meaning too.** In the knowledge page, searching the shared base only found facts containing your words. It now also finds facts on the same subject written in other words, if search by meaning is installed. Argoveil prepares these facts bit by bit: at first, only some are found this way.
- **The home page puts the most useful answers first.** If search by meaning is installed, a small model rereads the first results and reorders them a few seconds after your question, as the knowledge page already does.
- **Search by meaning no longer stops at 50 facts.** On the knowledge page, the others are now in the list, after the closest ones. If you take part in the shared base, it also searches your documents. This runs on your PC, nothing is sent.
- **A button to learn what is missing.** Under each answer on the home page, “Keep learning about this topic” opens “My topics” with your question already filled in. Nothing changes until you click “Save”.
- **The shared base better recognizes a sentence it has already checked.** A long sentence from the same page could be added a second time, for example when its final period was missing. The server now rejects it as a duplicate. Duplicates already there remain.
- **Without a graphics card, the AI on your PC takes over from ChatGPT.** With the light version and “ChatGPT and the AI on your PC”, ChatGPT now does everything, videos included, up to the quota limit chosen in Settings. After that, the AI on your PC checks facts for the shared base, slowly, until ChatGPT is back. You need to have chosen “Shared base” and installed the light version. If you already had this choice with the light version, Argoveil will now use your ChatGPT quota there.

## 0.9.83 — 2026-12-28

- **A site that answers badly no longer stops the task.** When a site sent a malformed response, the current task stopped. Argoveil now treats it like a site that is down and carries on with the rest.
- **The shared base and your own work now take turns.** If you take part in the shared base, Argoveil does one task for it, then one for you. Before, the shared base often waited 30 minutes. Your own tasks may therefore take longer. A PC without a suitable graphics card and without ChatGPT still only helps the shared base. The hidden setting that reserved a PC for the shared base is gone.

## 0.9.82 — 2026-12-27

- **A long video is no longer reported as stuck.** Argoveil tells the shared base when a task has not moved for 45 minutes. It wrongly counted a video whose analysis takes longer, even though it was moving forward frame by frame.
- **Video titles replace their codes.** During sorting and checking, the home page showed a code such as “dQw4w9WgXcQ”. It now shows the title of the video, and so does the video list. When Argoveil does not know the title, it says so and keeps the code next to it.
- **A clear message when Codex is missing.** If you chose ChatGPT without having Codex on your PC, Argoveil only wrote “Codex not found”. It now says what to do: install OpenAI’s Codex app and sign in, or choose another AI in the Settings.
- **The work details are translated in the English version.** Lines such as “3 videos to look at” were still in French there. The text of your facts is not changed.
- **A GitHub outage is no longer called a “limit”.** When GitHub is down, Argoveil says so and tries again an hour later, as before.
- **More verified facts reach the shared base.** A fact from TikTok, Instagram or a small site stayed on your PC, even once a known page such as the Minecraft wiki had proven it. It is now shared with that proof page. Its original link is never sent. Your documents, private links and private data stay on your PC, as before.
- **Your other machines look into those facts too.** If you ticked “My other machines help verify”, they receive the fact without its original link.

## 0.9.81 — 2026-12-27

- **“Waiting for their turn” also counts what is left of the current task.** Argoveil translates facts in batches of 100. During a batch, the “Facts to translate” line disappeared, even with thousands left. It now stays on screen with the number of facts waiting after this batch. The same goes for checks, pages, documents, sorting and deep research.
- **A page that was already read is no longer computed again.** To find the right passages of a web page, Argoveil redid the whole computation for every fact. It now keeps it on your PC (about 240 MB at most) and only redoes what changed on the page. The chosen passages stay the same.
- **Small tasks start faster.** The exchange with your other machines, translation and software tracking used to read the whole base first, for several seconds, without needing it.
- **Argoveil sends its work times and errors, and you can refuse.** If you take part in the shared base, your PC sends the time and failures of each task, the type of each error and where it happens in the code, tasks that no longer move forward, how many videos Argoveil could not analyze, and the kind of PC (graphics card, memory, chosen AI). This helps find what blocks or slows Argoveil down. Never a fact, a topic, a question, an address, a name or the text of the error. The home page tells you first, and nothing is counted before that. The box is ticked at first: you can untick it there or in Settings.

## 0.9.80 — 2026-12-27

- **Software tracking no longer stops after about twenty projects.** Without a key, GitHub accepts 60 requests per hour, and Argoveil then waited an hour. Software it already knows is now checked through its GitHub pages, which do not count towards that limit. On a real list, 202 out of 214 projects went through in one go, in under two minutes. New projects and those that have changed still go through the limit, so they may wait an hour or more.
- **The task details say why tracking stops.** When the GitHub limit is reached or GitHub does not answer, Argoveil writes how many projects are left to check in an hour. You see it by opening the task under “Last finished tasks” (this line is in French for now).

## 0.9.79 — 2026-12-27

- **One single base when you take part in the shared base.** In “Knowledge”, “My base” gives way to the shared base, and your facts verified on a public page are sent there by themselves, then validated. A search no longer shows the same fact twice, once in your words and once in the words of the page. “To verify” keeps what doesn’t have enough proof yet. “Only on this PC” keeps your documents and your verified facts that aren’t in the shared base, for example because of private data. Nothing is deleted. If you keep everything at home, nothing changes.
- **A simpler progress screen.** “Right now” shows one task, with one counter and one bar. What is waiting is listed apart, under “Waiting for their turn”, with the number of facts, pages or videos. The numbered boxes are gone, and the last finished tasks are folded inside “Work details”.
- **A real counter for the shared base.** Argoveil shows “1 of 20 facts checked”, then “2 of 20”, as soon as a fact is done. The total is the number of facts planned for this run: 5 at most on most PCs. Facts that could not be checked are counted separately. This counter replaces the one for facts checked during the day.
- **The step of each fact is shown.** You see whether Argoveil is searching the web, reading a page, choosing the useful passages, waiting for the AI’s answer or having the server check the proof. In “Work details”, each fact in progress has its own line.
- **Old facts and translations finally move forward.** The deep search of old facts and the translation of shared facts waited until no video was left. On a busy PC, their turn almost never came. Argoveil now does one batch of each between two batches of videos. A video you ask for still goes first.
- **A clear message when ChatGPT doesn’t answer.** Argoveil says “ChatGPT didn’t answer in time” instead of a long technical text with folder names.

## 0.9.78 — 2026-12-27

- **ChatGPT not answering no longer blocks Argoveil.** A request left without an answer blocked everything for 15 minutes. It is now stopped much sooner, after about 2 minutes if ChatGPT usually answers you in under a minute, then sent once more with twice the time. If it fails again, another PC will check that fact and yours moves on to the next one. After three failures, Argoveil stops for a moment and tries again after 1, 2, 5, then 10 minutes.
- **Detailed progress, whatever the task.** Under “Work details”, you see the current task and its latest lines, with each checked fact and its result. A “Shared base” box counts the facts checked today, and a list shows the last finished tasks and how long they took.
- **Shorter waits after a problem.** A task that stopped several times in a row is tried again after 10 minutes instead of 30. When your PC can no longer check other people’s facts, for example if web search is down, it tries again after 10 minutes at most, instead of an hour.
- **“ChatGPT only” without a graphics card checks facts much faster.** Before, the processor itself chose which passages of each page to show ChatGPT, which could take 40 seconds per page. ChatGPT now gets more passages, chosen in an instant. On 277 real pages, the right sentence is kept 256 times instead of 242. In exchange, ChatGPT reads two to three times more text per page, so your quota goes down faster.
- **The Argoveil creator’s own machines check several facts at once with “ChatGPT only”.** Their requests go to ChatGPT together, up to 20 facts per run. Nothing changes for other PCs, which check one fact at a time.
- **The Argoveil creator’s own machines also count the time spent and the failures for each operation**, to find what is slow. Only numbers and operation names are sent, never a fact, a topic or a link. Other PCs neither count nor send any of this.

## 0.9.77 — 2026-12-27

- **Without any topic, your PC helps the shared base grow with the facts it has already found.** If you chose the shared base, Argoveil keeps looking for proof of its facts even when their topic is no longer in your list. Before, those facts were stuck, with a message asking you to give them a goal. The ones it manages to prove go to the shared base, unless they come from a private source. A topic you pause stays paused.
- **Removing a topic no longer sets aside the facts that were waiting to be checked.** With the shared base, they are checked like the others. Those set aside before this version are not picked up again.
- **“ChatGPT only” without a graphics card now helps with the facts handed over by your other machines.** Before, the server did not offer them to a PC set up this way.
- **Sharing your facts no longer reduces the help you give others.** A PC registered less than 7 days ago can do 200 checks a day. The facts it shared were counted in that number, so it received fewer facts to check. They no longer count.
- **A PC with a problem no longer runs in circles.** If a single page can’t be read, Argoveil moves straight on to the next fact. If web search or the server fails to respond three times in a row, it does something else and tries again after 2 minutes, then less and less often, but at least once an hour. It also reports the type of problem to the shared base, without saying anything about your facts, so that it can be fixed.

## 0.9.76 — 2026-12-27

- **Argoveil can keep working without its window.** The first time you close the window, it asks whether to keep working, minimized near the clock, or to close completely. One click on the icon reopens the window. You can change your choice in Settings, “Language and updates”.
- **Start minimized.** If you tick “Open Argoveil when Windows starts”, you also choose whether it opens with its window or minimized. The question asked the first time you close the window offers this too.
- **The server owner's machines are no longer held back by the limit on their connection.** When several of those machines shared the same internet connection, their proven facts got stuck if too many facts were already waiting to be checked. The limits stay the same for everyone else, and every fact is checked as before.
- **Moved pages.** When a documentation page changes address by way of another known site, the shared server now finds it, as long as it ends up on the same site it started from. Before, its facts waited forever.

## 0.9.75 — 2026-12-26

- **The shared server prepares the work.** When it hands out a fact to check, it adds the pages of the Claude Code or Paper documentation that seem to cover it. Argoveil reads them first and searches the web only if they are not enough. When in doubt, the server adds none.
- **Fewer web searches.** For a hard fact, Argoveil searches the main trusted sites for the topic at once instead of one search per site.
- **More old facts checked by your other machines.** Some stayed on your PC because Argoveil did not know whether their YouTube video was public. It now asks, once per video. Facts from a private or unlisted video stay with you.

## 0.9.74 — 2026-12-26

- **Search for longer.** In Settings, “Engine and models”, you can paste a free Keenable, TinyFish or GitHub key. When a search engine reaches its limit, Argoveil moves on to the next one instead of stopping. Keys stay in the Windows vault. Without a key, nothing changes.
- **Software tracking hardly waits anymore.** Argoveil asks for version names through “git”, which does not count towards GitHub's limit of 60 requests per hour. It only queries the limited service for software that has changed, and once a week for the rest.
- **Read pages that look empty.** Some pages only show up in a real browser. Argoveil can now open them with Obscura, which you can download in Settings if you want (73 MB).

## 0.9.73 — 2026-12-26

- **Software tracking no longer gets stuck on one project.** When GitHub refused a side search, tracking stopped and always resumed on the same project. It now goes on with the next ones and redoes that search another day.

## 0.9.72 — 2026-12-26

- **A failing step no longer holds up the rest.** Before, a single step that stopped several times held everything up for 30 minutes. It is now set aside on its own, your videos and checks go on, and the home page tells you which one is waiting, with “Retry now”. If automatic updates are on, a fix is installed without waiting for this delay to end.

## 0.9.71 — 2026-12-26

- **The “Your other machines” step works.** In 0.9.70 it stopped with an error and held up everything else for people who had ticked the box.
- **Unticking “My other machines help verify” always takes your facts back.** If the server could not be reached, or if facts were being sent, some could stay on the server for up to 8 days. Argoveil now stops sending and retries until it has taken them back, including when you choose “Keep it at home”.

## 0.9.70 — 2026-12-26

- **Your other machines answer without waiting.** Sending your old facts and getting the answers back waited up to 30 minutes, along with the “Shared base” step. This now happens between two tasks, and right after you tick the box. All your old facts waiting for a new check are sent at once, instead of 200 at a time.

## 0.9.69 — 2026-12-26

- **ChatGPT: less time lost when Codex does not answer.** A request left unanswered for 15 minutes was sent again right away, losing up to 30 minutes. It no longer is. Argoveil also records how long each request takes, without its content, to choose a better time limit later.
- **Your other machines verify your facts.** If you have several linked PCs and the server owner has grouped them, a checkbox (off by default) hands your old facts waiting for a new check to your other machines through the server. Nobody else sees them, and they are erased from the server as soon as your answer is stored. Facts with private data, or whose source is not public, are not sent.
- **“Resume” is no longer forgotten.** If you clicked “Resume” while another reason to pause still applied (graphics card in use, game, chosen hours), your click was lost: Argoveil asked for a second click, or waited for its delay. It now keeps your click and starts again as soon as it can, never during a game. Meanwhile, the “Pause” button lets you change your mind.
- **Old facts waiting to be checked finally move forward.** They waited for every video and every new fact to be done: on a busy PC, their turn never came. When new facts need an in-depth search, every other search now goes to the old ones. A video you asked for always comes before them.

## 0.9.68 — 2026-12-26

- **The app in English is better translated.** The sky categories, the reason a fact is kept at home, and about 90 messages (backups, documents, shared base, machine test) were still shown in French. The update notification now appears in your language, and a test checks that these messages stay translated.

## 0.9.67 — 2026-12-25

- **The home page says what is waiting, and why.** It counts the facts whose topic has no goal, those whose topic you paused, and the verified facts kept only on your PC. The topics are named, and a button opens the right setting. “See what was shared” now counts the facts kept at home, reason by reason.
- **Shared base: clearer facts.** A fact received without a title now has one, taken from the address of its page (“Boss bar · minecraft.wiki”). If your window is in French, your PC's AI translates the English facts once the videos are done. The original sentence is still shown below, and it is the one your connected AI reads. A translation that changes a number or a command is rejected. The light version and “ChatGPT only” keep the facts in English.
- **Shared base: withdrawing published facts.** The server owner can withdraw old rewritten facts that are no longer well proven. Nothing is erased and the withdrawal can be undone.

## 0.9.66 — 2026-12-25

- **Your connected AI can suggest a topic.** Ask it to add a topic to learn or to pause one: the suggestion shows on the Argoveil home page, with “Accept” and “Decline”. Nothing changes without your click.
- **“My base” now shows only verified facts** and what comes from your documents. The others are in a separate part, “To verify”: nothing is deleted, and a fact joins your base if Argoveil finds proof. The home page answers with verified facts, and still points out what is contradicted.

## 0.9.65 — 2026-12-25

- **Open Argoveil when Windows starts.** New checkbox in “Settings”, off by default. Useful if the PC restarts on its own: Argoveil reopens its window after you sign in and goes back to work.
- **Fact checking: fewer good proofs lost.** The AI has to copy the sentence from the page that proves the fact, and Argoveil checks that the sentence is really there. It was rejected if the AI had shortened it with “...”, left out a formatting character, or if the fact was just a short command (“/advisor opus”). Argoveil now finds the actual passage in the page. A name written with different capitals, or “slash” instead of “/”, no longer causes a rejection either.
- **Shared base: channels on the same topic take turns.** Videos from a second channel used to wait until every video from the first one had been handed out. Within a topic, the server now takes one video from each channel in turn.

## 0.9.64 — 24/12/2026

- **Shared base: TikTok accounts followed by the server**, in addition to YouTube channels. Their videos only go to up-to-date PCs (0.9.64). A fact found in one of these videos is shared with the page that proves it as its source; facts from your own TikTok videos stay on your PC, as before.

## 0.9.63 — 24/12/2026

- **Shared base: a second reading instead of a second source.** A fact translated or reworded from a tool's official documentation stayed on hold, because no other site mentions it. For the base owner's facts, another trusted PC with a graphics card now rereads the sentence already found: if it states the whole fact, the fact is validated, otherwise it stays on hold. Measured on 149 facts reread by hand: 77 good ones accepted out of 124, and 2 poorly proven ones out of 25. Bug fixes (“Fixed …”) have been left out since.
- **Shared base: YouTube channels followed by the server.** The base owner picks channels; the server checks them every 6 hours and adds their new videos to the shared list, analyzed by the PCs that help. A trusted PC takes up to 20 a day instead of 5.
- **Shared videos: only for PCs that can analyze them.** A PC with a graphics card but no video engine installed could take a video and hold it for two days without doing anything with it. Older versions no longer receive any until they update.

## 0.9.62 — 24/12/2026

- **Light version: less memory.** The AI that checks facts on the processor uses 2.9 GB instead of 4.6 (measured on a small PC). It reads about 10% slower and writes at the same speed.

## 0.9.61 — 24/12/2026

- **Shared base: correct counter.** The home page could show "4 of 3 for this step".
- **Shared base: visible progress.** While checking, the home page shows the current fact ("fact 3 of 5") and the number of facts checked today, instead of staying on the same number.
- **Your shared facts: clearer wording.** "Waiting" suggested that your facts had not been sent. They are shared, but not validated yet.

## 0.9.60 — 24/12/2026

- **Automatic update: delayed less often.** GitHub allows 60 requests per hour for one internet connection. Project tracking now stops when fewer than 10 are left, to leave room for the Argoveil update, and continues an hour later.
- **AMD cards: no startup test requested any more.** With a video engine connected by hand on an AMD card, Argoveil waited for a test these cards cannot run: that PC analyzed nothing and checked nothing for the shared base.

## 0.9.59 — 24/12/2026

- **AMD cards: checking keeps more good proofs.** Argoveil now uses the meaning model there, which picks the right passage in a page. Measured on an RX 5700 XT with 120 proofs checked one by one: 43 good proofs kept out of 75, against 28 before; in exchange, 8 bad ones get through out of 45, against 2 before. This is the level measured on an NVIDIA RTX 2080 Ti card (39 and 9). Choosing the passage takes time: about 17 seconds per proof instead of 12. The model is installed with the video engine.
- **AMD cards: images read faster.** 13.4 seconds per reading instead of 15.4, with slightly more on-screen words read. Argoveil offers to update the video engine.
- **Shorter "Add" page.** The form to follow a channel is folded: the progress of your videos moves up.

## 0.9.58 — 24/12/2026

- **Fewer good proofs refused.** When the small proof reviewer decides that a page does not prove the whole fact, the local AI now reads the excerpt again, looking for what is missing. If it finds nothing missing, the proof is kept. Measured on proofs checked one by one: out of 50 good proofs wrongly refused, 12 are recovered; out of 22 rightly refused, 1 gets through. This second look takes about 5 seconds per proof refused by the small proof reviewer. Measured with Qwen3.5-9B on an NVIDIA card. Nothing changes without the small proof reviewer, with ChatGPT, or when checking on the processor, which was not measured.
- **The official Ray and Xinference documentation is recognised**, for facts about these tools and only with the "latest" pages. Most "Likely" facts already proven by these pages are raised automatically when Argoveil checks the GitHub projects in your base; those boasting about speed or gains stay "Likely". These two sites also join the known sites for sharing.

## 0.9.57 — 24/12/2026

- **The official vLLM documentation is recognised.** A fact about vLLM proven by docs.vllm.ai stayed "Likely": this site was missing from the list of official documentation. It now counts as official, for facts about vLLM and only with the "latest" and "stable" pages: pages for older versions may be out of date. Facts already in your base are raised automatically at the next check of GitHub projects. This site also joins the known sites for sharing.
- **Trick addresses refused.** An address with a step back ("/../") or a backslash can no longer count as a tool's official documentation. Sharing already refused it.

## 0.9.56 — 24/12/2026

- **The shared base is better sorted.** Shared facts arrive without a category, because nothing personal leaves your PC: 2,460 out of 3,620 ended up in "Other". They are now sorted by the address of their proof: a page from the Minecraft wiki goes to "Video games", for example. No AI is used and nothing changes in the base. On 6,112 facts already sorted by the AI, the address gives the same category 5,953 times. A site Argoveil does not know yet still goes to "Other".
- **Older facts wrongly set aside are reread once.** Facts marked "not in the video" by earlier versions are reread with the right passage, then searched on the web. This runs after all waiting videos, at about 13 seconds per fact. The gain is modest: out of 60 facts tried, 9 become "Likely" and none "Verified", because many only exist in the video. This rereading needs a graphics card or the “ChatGPT only” mode.

## 0.9.55 — 23/12/2026

- **Fewer facts wrongly set aside.** Before checking a fact on the web, Argoveil rereads the part of the video it came from. On a long video with very busy screens, it often reread the wrong part and set the fact aside as "not in the video". It now looks near the fact's timestamp and gives more weight to rare words. Measured on one video of this kind: 221 of 240 facts set aside are found again. Without the AI, the right passage is given for 677 facts out of 762, up from 224 (measured on up to 121 videos).
- **Numbers are watched more closely.** The AI is poor at noticing a changed number. If a number in the fact is missing from the passage reread, the fact is never accepted on the video alone any more: it goes through the web search. If the wrong number appears elsewhere in the same passage, this check can still miss it.
- **Checking takes longer on some videos**, mostly those with busy screens: more facts go all the way to the web search. A fact found again in the video is not yet a verified fact.
- **Not affected:** facts already checked or already set aside are not gone over again.

## 0.9.54 — 23/12/2026

- **A real progress bar while facts are being sorted.** With a single video to sort, the bar stayed at 0 until the end. It now moves with every part read and shows the parts read, the facts found and an estimate of the time left, after about a minute. The video title appears when it is the only one being sorted. The number of facts can drop slightly when duplicates are removed.
- **Rereading difficult screens:** Argoveil tells you which pass is running. The bar starts again from zero on each pass.
- **After a pause**, the old sorting progress no longer comes back while the AI is loading. Sorting an interrupted video still starts again from its beginning.
- **Nothing changes in the facts found.** With ChatGPT only, sorting has no parts to read: the display stays as before.

## 0.9.53 — 23/12/2026

- **Screens full of small text are read better.** When Windows sees a lot of text on screen, the AI on your PC now gets the large image straight away. Before, it got a reduced one and guessed some of the words. Measured on the busiest minute of one video: 95% of the words the AI wrote are also seen by Windows, up from 73%, and it finds 55% of the text Windows sees, up from 31%. In return, slightly fewer numbers and addresses are confirmed by Windows: 126 instead of 142, mostly technical log lines. Mistakes are still possible. This needs an NVIDIA card with at least 7 GB free; otherwise nothing changes.
- **Videos in Hindi are transcribed faster.** Argoveil repeated the same transcription several times for nothing. On the first 6 minutes of one video: 3 min 30 instead of 23 min 30, with almost the same amount of text. Other languages were not measured.
- **After a pause**, Windows no longer reads the whole screen again from the beginning: it only redoes about the last minute of work done before the stop.
- **Reading time.** A screen full of text still takes very long to read: 17 minutes for that single minute of video, compared with 19 and a half with 0.9.52 and 11 with 0.9.51, which read far less text. An ordinary video can also take longer than with 0.9.52: 92 seconds instead of 80, and 149 instead of 109, on two videos under a minute long, each tried once.
- **Correction to the 0.9.52 notes:** 18 minutes instead of 23 only holds for the 6 videos tried. On a video full of text, the re-reads can take much longer than that gain.
- **Not covered:** videos already analysed, and those ChatGPT watches itself.

## 0.9.52 — 23/12/2026

- **Fewer missed facts.** After the first pass, the AI on your PC reads again what is said in the video and looks only for what is missing. Tried 3 times on 4 videos, with 80 reference facts: about 2 missed per try, down from 9. There are also more facts to check afterwards, about 20% more in this test.
- **Faster image reading** with an NVIDIA card that has enough free memory: up to 3 groups of images read at the same time. On 6 videos and an RTX 2080 Ti, about 18 minutes instead of 23. With less than 7.4 GB free or an AMD card, Argoveil reads one group at a time, as before, and the re-reads below can add a little time.
- **More on-screen text read.** Long lines are no longer cut at 160 characters. When Windows sees words the AI missed, the image is read again on its own.
- **Fewer invented numbers.** When text is very small, the AI sometimes wrote a number or an address at random. If Windows does not see them on screen, the image is read again at a larger size; whatever stays doubtful is marked and always checked on the web. This check needs an NVIDIA card with at least 7 GB free, and a screen with enough text for Windows to read it well.
- **After a pause**, images already read again are not read a second time.
- **Not covered:** videos already analysed, and those ChatGPT watches itself.

## 0.9.51 — 23/12/2026

- **Facts that make sense on their own.** The AI on your PC now writes a full sentence, with the name of the software or game in front when the video or page gives it, instead of just "/config". Facts are still written in French. On 12 videos reviewed, 71 facts before and 73 after, in the same reading time.
- **Fewer facts left in English.** A fact left in English is translated into French by the AI on your PC. Argoveil compares the translation with the original: if a number, a command, a common unit or a negation differs, it refuses the translation and the fact stays in English. This check does not catch every change of meaning. The original text is kept in your base. Out of 981 facts tried, 822 translations were accepted; a clumsy sentence is still possible.
- **No more duplicate fact numbers.** When facts had been removed from the base, Argoveil could reuse a number already taken and mix up two facts. Duplicates already present are not changed.
- **Followed accounts:** a TikTok account whose name looks like a YouTube address is now read as a TikTok account.
- **Not covered:** facts already in your base, and videos that ChatGPT watches itself.

## 0.9.50 — 23/12/2026

- **Follow a channel or an account.** In "Add", paste the link of a YouTube channel or a TikTok account. Argoveil checks every 6 hours for a new video, tells you and analyzes it before the other videos. You can also ask for the last 50 videos. **Instagram isn't possible:** it requires signing in and forbids reading accounts automatically.
- **Contradicted facts are visible.** When a false or contradicted fact answers your question, Home shows it separately, under "Careful, contradicted". Before, it only said it had nothing good.
- **"Verified" is more precise.** You now read "Read on a reference page" when the only proof is the page the fact comes from, and "Verified, confirmed elsewhere" when a page on another site confirms it. No fact changes status.
- **A failed video says why**, with its title and what to do: private video, refused by the site, disk full… Videos that failed before this version often show "cause not known".
- **First start in 4 screens** instead of 9. Recommended choices are already ticked and the download comes last: as soon as it is finished, the work begins by itself.
- **Home shows the progress** of the current step and the last fact kept.
- **Simpler words:** "the AI on your PC" and "ChatGPT" everywhere on screen, instead of technical names. Field borders are easier to see.

## 0.9.49 — 22/12/2026

- **Fewer false proofs.** Argoveil sometimes accepted a page about something else with the same name: a game's `/help` command for a piece of software's, for example. When a page seems to prove a fact taken from a video, the AI on your PC now checks that it is about the same thing as the video. If not, the page is rejected and the next one is read.
- **Measured on 206 real cases** reviewed by hand, some of which were used for tuning: 46 off-topic pages rejected out of 47, 151 good ones kept out of 159. Expect about 1 more second per accepted page.
- **Not covered for now:** the shared base, documents and analysis by ChatGPT. Facts already in your base are not all reviewed at once.

## 0.9.48 — 22/12/2026

- **A simpler interface.** The menu goes from 9 pages to 5: Home, Add, Knowledge, Ideas and Settings. Home keeps the essentials: your question, what Argoveil is doing right now and your base.
- **All the options in one place.** Settings fits in 8 lines, each with a one-sentence explanation and your current choice on the right. Click a line to open it. “My topics”, “My AI” (now “Connect my AI”), “AI instructions” (now “Examine a link”), “Pause 2 hours” and Help are there now. Your settings do not change.
- **“Get advice”** opens from Home, under the question.
- **Shorter texts** about sharing and ChatGPT. What is sent or shared is still written in full.
- **AMD cards: no more dead end after switching to the full version.** Argoveil asked for a machine test that AMD cards cannot run, and nothing started. It now offers to install the video engine, and the test button no longer appears with these cards.
- **Fixed:** seeing the opening explanation again emptied settings on screen, and saving right after could erase your topics. Changing the language no longer loses a topic you are still writing. The engine folder button no longer saves a sharing choice you have not confirmed yet.

## 0.9.47 — 2026-12-22

- **Facts wrongly filed as "opinion" are now checked.** The AI sometimes puts a fact in a category it made up, such as "command" or "setting". Argoveil then took it for a mere opinion and never checked it. It is now checked like any other. Older facts affected by this are also sent back for checking, and nothing is deleted; those on a subject that has no goal, or is paused, wait until you resume it.
- **Safer proof.** If a fact names a package (`@author/name`), a dotted identifier (`com.author.game`) or a command (`/name`), the page must contain it too, otherwise it does not count as proof. Out of 178 already accepted proofs rechecked this way, 4 were wrong or incomplete.
- **AI engine stopped in the middle of checking: facts are no longer set aside.** Argoveil stops and resumes at the same fact. Before, it filed the following ones as "off topic".
- **17 more official documentation sites** are recognized, including Playwright, Next.js, Supabase, Blockbench, Fabric and NeoForge.
- **AMD cards: a longer test.** Still on a single card, a Radeon RX 5700 XT: 6 more videos watched without errors, with 973 of 974 spoken words matching an NVIDIA card, but only 619 of 791 on-screen words. On-screen text is therefore still less complete.

## 0.9.46 — 2026-12-22

- **AMD cards with at least 8 GB can now watch videos (new, still young).** Argoveil recognizes the card and offers the full version. Tested on a single card, a Radeon RX 5700 XT: across 3 videos, 563 of 566 spoken words and 397 of 428 on-screen words match those from an NVIDIA card. It is slower: about 9 minutes for a one-minute video full of text. The benchmark does not support these cards yet.
- **Already on the light version with an AMD card? Nothing changes by itself.** Pick the full version in Settings if you want it. On a first install, a broken NVIDIA card next to an AMD card with at least 8 GB now gets the full version, using the AMD card.
- **Fewer repeats.** A fact found twice in the same video or page, with the same subject and the same text, or the same command, is now kept only once, right at the sorting step. Out of 18,793 facts, this removes 891. Checking already discarded nearly all of them, but only after studying them for nothing.
- **With an NVIDIA card, there is nothing to download again.**

## 0.9.45 — 2026-12-22

- **Broken NVIDIA card next to another card: Argoveil picks the light version.** When an NVIDIA card is present but does not respond (missing driver, or card error), Argoveil thought it was “unknown” and offered the full version, which cannot work. It now offers the light version and says so clearly. A full version chosen by mistake, with no engine installed, switches to the light version on its own.

## 0.9.44 — 2026-12-22

- **Refused certificate: the new attempt really works.** In 0.9.43, Windows did add the missing root certificate, but Argoveil kept its old list of root certificates until it was restarted, so the error came back. Each attempt now reads Windows' root certificates again.

## 0.9.43 — 2026-12-22

- **Engine download: a refused certificate no longer stops everything.** GitHub now serves its files with a new certificate. On some PCs, Windows did not yet have the root certificate that validates it, and the download stopped with “The certificate of the ffmpeg.zip server is refused”. Argoveil now asks Windows to validate the address, which adds the missing root certificate, then tries again. Every file's fingerprint is still checked.

## 0.9.42 — 2026-12-21

- **The ChatGPT limit follows your weekly quota.** The share you keep (for example 50%) now counts on the weekly quota. The 5-hour quota is used to the end: Argoveil only stops when it is empty, then resumes when it comes back. Before, the same limit applied to both, and Argoveil often stopped while plenty of weekly quota was left.

## 0.9.41 — 2026-12-20

- **A faster AI engine for NVIDIA graphics cards.** The small model that picks passages from pages reads almost twice as fast (41 chunks per second instead of 23). On 70 real facts, checking goes from about 17 min 30 to 13 min 30. On 48 groups of images from 6 real videos and on 60 facts to judge, accuracy stays the same, with no false proof accepted.
- **An engine update, started from Argoveil.** The “Update the engine” button downloads the programs again, about 880 MB. Until you click it, Argoveil keeps using the old engine.
- **The light version has nothing to download again.** Before, any engine change for NVIDIA cards made it start over.
- **Security: a TikTok address is checked in full**, not only by its ending.

## 0.9.40 — 2026-12-20

- **Checking is faster.** On 70 real facts, with an 11 GB graphics card: 17 min 30 instead of 26 min, with just as many “Verified” facts. Argoveil no longer reads pages that cannot change the result, and a page already read is not read again for the next fact.
- **The right passage is found more often.** With a graphics card of 10 GB or more, the AI receives 8 passages of the page instead of 4, with no repeated text. On 277 real pages, the right sentence is included 258 times instead of 242.
- **Long pages are read better.** The very end of a page could be missed, and a table of numbers or a text in Chinese could make Argoveil give up reading by meaning. This is fixed.
- **Very large pages are read up to 10 MB**, instead of 3 MB. Beyond that, Argoveil notes it in its log.

## 0.9.39 — 2026-12-20

- **Better ideas.** A second check drops ideas that are obvious, vague or from another field. If nothing is really useful, Argoveil suggests nothing.
- **Two buttons under each idea: “Useful” and “Not useful”.** A “Not useful” idea is no longer shown, and the AI takes your opinions into account for the next ones.
- **With “Astra + Qwen”, ChatGPT also picks the ideas**, at most once a day per topic, within the quota limit you chose. It receives your goals and facts taken from your videos. Without quota, Qwen does it on your PC. With “Qwen only”, nothing is sent.
- **Installing the analysis engine no longer stops** when Windows briefly locks a file.

## 0.9.38 — 2026-12-20

- **Older “Likely” facts are counted again.** If the page that supports them is now recognized as official, they become “Verified”. Before, only new facts benefited. A performance figure or praise is never upgraded this way.
- **15 more official documentation sites**, each one only for its own tool: QGIS, DJI, Filmora, LTX, Meshy, PolyAI, Heroicons, TypeGPU, Phoenix, Hermes Agent, RedAmon, OpenAI, Chrome, LiteRT and Blender (developers).

## 0.9.37 — 2026-12-20

- **A video that YouTube refuses at random no longer fails at the first refusal.** Argoveil tries again up to 3 times. A deleted video is still reported right away.

## 0.9.36 — 2026-12-20

- **New “Ideas” page.** Once a day, the AI picks at most 3 ideas to try per topic, from what your videos show. Each idea keeps its source video. They are leads, not verified facts.
- **A GitHub project's own page counts as official for that project**, if it is well known enough and not a copy. It never confirms a performance figure or praise: the project is talking about itself.
- **A plain description of a screen that the web cannot confirm is filed as “shown in the video”** instead of “not verified”.
- **The sentence used as evidence is highlighted** when you open the source page, if the browser can find it.
- **Videos open in a small window**, at the right moment, without leaving Argoveil (YouTube and TikTok).
- **2-hour pause**: Argoveil then starts again by itself.
- **A Windows notification** when your videos are done or when Argoveil needs you. You can turn it off in Settings.
- **The form to report a problem is now in English too.**

## 0.9.35 — 2026-12-20

- **Shorter, clearer facts when ChatGPT watches your videos.** One sentence = one idea, and the software it is about is always named.
- **A fact seen on screen is no longer thrown away because nobody says it aloud.** It is now searched on the web, like the others.
- **More official documentation recognized**: Docker, Git, GitLab, GitHub, Python, MDN, Vulkan, FFmpeg, DaVinci Resolve, Auto-Editor, OpenClaw, YouTube Help and BentoBox. Each one counts only for its own tool.
- **Fewer notions outside your goals**, and less time lost searching again for long facts or facts with numbers that the web almost never confirms.
- **TikTok photo posts are analyzed** with their cover image, sound and text. They used to fail. TikTok does not provide the other photos.
- **New, optional: a small model rereads the evidence** (Settings, 0.41 GB, on the processor). With the AI for small PCs, out of 448 false facts in our exam, 40 are accepted instead of 162; in exchange, 363 correct facts out of 448 are kept instead of 399. With the largest model, the gain is not clear.
- **A deleted video or a page cut short no longer stops the current step.**

## 0.9.34 — 2026-12-19

- **Argoveil keeps working when its window is hidden behind others.** Windows and Edge can put a window to sleep when you no longer see it: Argoveil thought it was closed, stopped, and “Resume” did nothing. It now asks Windows whether its window is still open.
- **Nothing changes when you close it**: the work stops, as before.

## 0.9.33 — 2026-12-19

- **Status and pause are now separate.** At the top, a text says what Argoveil is doing (“Checking facts”, “Analyzing a video”…) with a real “Pause” button next to it. Before, you had to guess that clicking “Working” paused it.
- **Adding a video is easy to find** on the home page, above “Right now”.
- **Proofs are in plain sentences**: “Confirmed by this site”, with the quote. A fact that is only probable says “Supported by”. The full note stays under the check details.
- **The “My AI” page is less technical**: one button to copy the message, and the complicated text is folded away.
- **“Ask” becomes “Get advice”**, so it is no longer confused with the instant search on the home page.
- **The Knowledge list shows the start of each fact**, so you can tell apart those with the same title.

## 0.9.32 — 2026-12-19

- **A small PC prepares, a strong model decides.** The light AI used by small PCs accepted too many wrong facts: 25 out of 40 in our tests, even with a second reading. It still looks for the useful page and sentence, but a fact in the shared base is only validated or set aside with the opinion of at least one stronger model, on a graphics card or through ChatGPT.
- **Facts already validated do not change.** A fact prepared by small PCs is still offered to more powerful PCs; if few of them are connected, it waits a little longer.
- **If you help with “ChatGPT only” and no graphics card, install this version.** Earlier versions do not tell the server which model they use: their opinion counts as a small model's until the update.

## 0.9.31 — 2026-12-19

- **A new look, same spirit.** Home opens under an observatory dome, with one big question. The menu moves to the top, and the letters are easier to read.
- **A clearer sky.** Each topic now has its own place, constellation and name. A compass shows where you are: whole sky, one topic or one star. The list is on the right, with a button to watch the video at the right minute.
- **Fewer wrong facts accepted.** Before marking a fact “Verified” or “Likely”, the AI on your PC compares it a second time with the page, and a fact with one changed word is refused outright. On 80 test cases with the most used AI, wrong facts accepted drop from 17 to 6 out of 40. Checking takes about a quarter more time, and two true facts out of 40 wait for another try.
- **Safer choice of AI during installation.** Two web pages used by the test had changed, and the right AI could be narrowly refused. Those two pages are removed from the test.

## 0.9.30 — 2026-12-19

- **Small PCs help the shared base faster.** To check a fact, Argoveil first picks the most promising parts of a page instead of reading all of it again. On six long test pages, this choice takes 2.5 times less time, with almost the same accuracy (132 right passages out of 141, versus 133).
- **Argoveil says why it is waiting**, with the useful button next to it: install the engine, resume, retry, change the hours or add a video. At the top, “Up to date” replaces “Working” when there is nothing to do.
- **A shorter menu**: Home, Ask, Knowledge and Settings. The rest is under “More”.
- **Home shows what you bring** to the shared base: facts shared, validated and waiting.

## 0.9.29 — 2026-12-19

- **Automatic updates no longer wait six hours.** Before each new task, Argoveil looks for a new version. If there is one, it installs it, reopens, then carries on. The current task always finishes, and nothing installs while a game is running or while paused.
- **Restoring a backup fails less often.** Windows sometimes refused to move a folder that another program was reading. Argoveil now retries for a few seconds.

## 0.9.28 — 2026-12-19

- **Argoveil can update itself.** New box in Settings, unticked at first: “Install updates automatically”. Six hours after its release, a new version installs without a click. Argoveil first finishes the current step, installs nothing while a game is running or while paused, then closes and reopens on its own. Your base and settings stay in place. A version withdrawn in the meantime is not installed. If an installation fails, Argoveil does not insist and lets you install it with a click.
- **The old page closes before the installation**, instead of staying on screen until Argoveil comes back.
- **A brand-new topic starts right away.** The full version now looks for one video a day for each of your topics; before, it waited until it already knew something about them.

## 0.9.27 — 2026-12-19

- **“ChatGPT only” can now look for videos on its own, even without a graphics card.** New box, unticked at first, under the quota limit: “Also look for videos on my topics”. Every day Argoveil finds at least one video per topic, if YouTube has a new one, and ChatGPT watches it within the limit you chose.
- **The shared base fills its list topic by topic.** It only looked for new videos when the whole list was almost empty: a hundred videos on one topic kept the others from getting any. It now tops up every topic that runs low, and videos are handed out in turn between topics.

## 0.9.26 — 2026-12-19

- **“ChatGPT only” now analyzes videos on a PC without a graphics card.** The light version always blocked them, even when ChatGPT did all the work. It now takes your videos and, if you ticked the box, those of the shared base. About 210 MB of small tools download on their own, once.
- **In the light version, “ChatGPT only” also does what comes next**: sorting facts, checking them on the web and answering your AI, within the quota limit you chose. Argoveil does not look for videos on its own there.
- **The search for what the shared base is missing is more precise**: better-chosen notions, videos closer to the topic, topics served in turn.

## 0.9.25 — 19/12/2026

- **Help with videos too.** New box, unticked at first: when you have no videos waiting, your PC analyzes a public video from the shared list (5 a day at most, full version only). What the video mentions without explaining is then looked up on web pages and checked, even if you did not choose that topic.
- **The shared base finds its next videos on its own.** When the list runs low, a trusted PC spots what is missing from the weakest topic, and the server looks for public videos nobody has seen yet. The owner still chooses the topics.
- **Checks are useful more often.** A second proof from the same site does not count: trusted PCs now know which sites were already used and look elsewhere.

## 0.9.24 — 19/12/2026

- **Updates are announced much sooner.** When a version comes out, the shared base tells the connected Argoveil apps, which fetch it without waiting 6 hours. The file still comes from GitHub, is still checked, and nothing installs without your click. You need to have chosen “Shared base”.

## 0.9.23 — 19/12/2026

- **Helping the shared base wastes far less time.** Argoveil often read pages whose proof is not allowed to be sent, and all that work was lost. It now looks at 20 results instead of 5 and drops those pages before reading them. The list of accepted sites does not change.
- **The “Knowledge sky” step can no longer restart forever.** When two facts had the same number, the step kept looping and held back the rest of the work.
- **Server: a trusted key can send up to 500 facts at once**, instead of 20. The limit does not change for others.

## 0.9.22 — 19/12/2026

- **Shared facts no longer get stuck before being sent.** When the server cannot check a YouTube video, the fact is still sent, with its proof page as the source and without the video link. With a private or unlisted video, the fact always stays on your PC.
- **Sending is faster**: 100 pages and 30 videos checked per run, instead of 30 and 10.
- **A fact kept back because its page did not answer is now retried every day**, not every week.
- **Server: a tool's official documentation is now recognised** (Claude, NVIDIA, llama.cpp…) when the fact is an exact sentence from the page. These facts were waiting for nothing.

## 0.9.21 — 19/12/2026

- **A PC with nothing to check gets back to work much faster.** It used to ask for work every 10 minutes. It now looks every minute, without loading any AI, and resumes as soon as a fact is waiting.

## 0.9.20 — 19/12/2026

- **We can finally tell why a PC isn't helping the shared base.** Argoveil tells the server whether it can help, and if not why: quota too low, Codex missing, paused… It only sends that reason and its version, never the name of a game, a file or an account.

## 0.9.19 — 18/12/2026

- **ChatGPT quota: enter 0 to remove the limit.** A negative number, or one above 95, can no longer be typed.
- **Update stuck, “DeleteFile failed; code 5”**: if an Argoveil program was still open, the installation stopped halfway and Argoveil no longer opened. The installer now closes every Argoveil program itself before replacing the files. It touches no other program.

## 0.9.18 — 18/12/2026

- **Your settings apply as soon as you click**: before, a choice such as “Astra + Qwen” lit up on screen but was only saved with the button at the very bottom, then waited for the current videos to finish. Sharing with the shared base still needs “Save”.
- **“Astra + Qwen”: you also choose the quota limit** where Astra stops; Qwen takes over.
- **“Send my log to the team” button** (Home, Work details, Log; or Settings): you read the report, then send it in one click. Paths, addresses, keys, your Windows account name and your PC name are removed. It is deleted from the server after 30 days.

## 0.9.17 — 18/12/2026

- **ChatGPT only: you choose where it stops**: two numbers in Settings and at first launch, for background work (50% of quota left by default) and for your videos and requests (20%). Home shows them.
- **Graphics cards under 6 GB**: some (4 GB for example) were given the full version, which the engine then refused. The PC stayed stuck on “The video engine is missing”. It now switches to the light version on its own.
- **“ChatGPT only” no longer asks for anything**: installing becomes optional, and Home shows what Argoveil is doing or why it is waiting (Codex missing, quota…).
- **Light version**: the install screen no longer shows the size of the full version.

## 0.9.16 — 18/12/2026

- **“ChatGPT only” really helps, without a local AI**: a PC without a large graphics card (light version) still waited for the local AI and never helped the shared base. ChatGPT now checks the facts instead, and the 2.5 GB local AI is no longer downloaded.
- **“ChatGPT only” helps from the first launch**: checking a fact stopped with an error until the engine was installed.
- **Available on every PC**: at first launch, “ChatGPT only” can be chosen even if the PC cannot analyze videos.

## 0.9.15 — 18/12/2026

- **Closing the window really closes Argoveil**: the program and its model stop completely within about 30 seconds. Before, it stayed paused in the background. Minimizing the window does not stop it.
- **Updates seen sooner**: Argoveil now checks for a new version every time its window opens (at least 10 minutes between two checks). Before, it kept running in the background when the window was closed, and reopening the icon checked nothing for up to 6 hours.
- **Always the latest**: a version already downloaded is replaced if a newer one comes out before it is installed.

## 0.9.14 — 18/12/2026

- **Quota also kept in “Astra + Qwen” mode**: before each video, Argoveil checks the ChatGPT quota. If 20% or less is left (5 hours or week), or if the quota cannot be read, Qwen watches the video instead of Astra.

## 0.9.13 — 18/12/2026

- **Videos by Astra, less quota**: reasoning is now set to low. On the test video, almost as many facts (25 against 26) for less than half the text read by the AI.
- **Lost videos**: Astra's answer now has an enforced format. A badly written answer could lose the analysis.
- **Astra only sees the video**: Codex can no longer run commands on the PC or search the web during an analysis. It used to read its own history to find out the quota.

## 0.9.12 — 18/12/2026

- **Shared base right away**: on a new installation, the shared base is read as soon as it is chosen, without waiting for the video engine or the speed test.
- **Three ways to work**: “Astra + Qwen”, “Qwen only” or “ChatGPT only (Astra)”. With the third, the ChatGPT subscription does the videos, the checks and the help for the shared base; Qwen is never used.
- **Careful with the quota**: each task has its own model (Astra for videos, Sol to judge evidence, Luna for small tasks), requests are sent in batches, and part of the quota is always left for you. Without quota, the work waits and starts again on its own.

## 0.9.11 — 18/12/2026

- **Shared base, blocked facts**: a fact whose sentence really is on the page is no longer refused because an apostrophe or a dash is written differently. The sentence is now sent exactly as the page writes it. Reviews benefit too.
- **Weekly retry**: a fact kept on the PC because its page could not be confirmed is tried again once a week, with all privacy checks.
- **Kept facts**: the reason is stored for the last 5,000 (200 before).

## 0.9.10 — 18/12/2026

- **Reviews no longer get stuck**: the AI's answer now has a limited length. On a PC without a graphics card, a single page could take more than 10 minutes and stop the whole review.
- **Page too slow**: it is skipped and the next page is read.
- **Shared base**: during its first 7 days, a new PC can do 200 reviews per day (10 before) and send 100 facts per day (30 before).

## 0.9.9 — 18/12/2026

- **Shared base map**: in “Knowledge”, two buttons, “My base” and “Shared base”. The shared map shows the validated facts and those waiting for review, clearly marked. It only appears with the “Shared base” choice and updates every hour.
- **Independent review**: a fact waiting for review arrives without its evidence, and never with the name of the person who proposed it.
- **Untitled facts**: the first words of the fact are used as its title.

## 0.9.8 — 18/12/2026

- **Joining the shared base**: abuse coming from a few networks can no longer lock out new participants for the day.

## 0.9.7 — 18/12/2026

- **Privacy, wikis**: an old revision of a page is never used as a source anymore. The sentence must be on the current page.
- **Privacy, shared base**: an old piece of evidence whose quote contains a link that is not in its public form is removed from the server.

## 0.9.6 — 18/12/2026

- **Topic is optional**: on first launch, you can start without writing a topic, for example to only help the shared base.
- **Shared base**: sending no longer slows down as it goes along.

## 0.9.5 — 18/12/2026

- **Installer welcome page**: before installing, it tells you how much space to plan for and which graphics card is useful for video analysis.

## 0.9.4 — 18/12/2026

- **Installer in French or English**: you are asked to choose the language at the start of the installation. The uninstaller is translated too.
- **Only one window**: after an update or a restart, the old Argoveil window closes by itself.

## 0.9.3 — 18/12/2026

- **Knowledge sky**: the coloured glows added in 0.9.2 are gone. When groups overlapped, they hid the stars. Stars are bigger when there are fewer of them.
- **Website**: it shows its texts and its title again.

## 0.9.2 — 18/12/2026

- **Language**: on first start, choose Français or English (can be changed in Settings); README and help pages are also in English. A few rare messages and the facts in the base stay in French.
- **Clearer knowledge sky**: the stars are no longer all linked together. Each group has a glow; point at or choose a star to see only the facts close to it. As you zoom in, group names appear, like on a map. A group without a name takes the title of its most connected star.
- **Shared base**: on a PC with a lot of pending work, its turn never came. It now gets its turn, at most every 30 minutes.
- **Installer**: building it stops if the bundled Python does not start. The first 0.9.0 and 0.9.1 installers had this defect (shortcut doing nothing): install the new version over it, your base is not touched.

## 0.9.1 — 18/12/2026

- **First launch: “How do you want to use Argoveil?”** Right after your PC is measured, a single step gathers your choices, in simple sentences: what you want (search your base, always available; analyse your videos; help the shared base), the analysis engine and when Argoveil resumes after your games. What your PC cannot do is greyed out with the reason, and the suggestion follows the measurement. Nothing is shared if the “Help the shared base” box is not ticked. Everything can be changed later in Settings. Your topics stay in the last step.
- **Choice of video analysis engine** on first launch and in Settings: **Qwen on this PC** (default: free, unlimited, nothing leaves the PC) or **GPT-6.3 Astra through Codex** (your Codex app and your ChatGPT subscription; sees the picture and hears the sound; about 4% of the 5-hour quota for a 7-minute video; the video is sent to OpenAI). Astra returns its facts in the same format as Qwen's sorting: verification, the base and the shared base do not change. If Codex is missing, not signed in, out of quota or answers badly: a clear message in the log, and the videos in the batch are analysed with Qwen (a single try, no loop). Transcription is still done on your PC, as with Qwen: the check “is the fact in the video?” relies on it, never on Astra's facts; a fact that Astra only saw on screen keeps that mark and its timestamp, and always goes to web research. A sorting run whose videos all come from Astra does not start Qwen.
- **Fix: shared base server test on Linux.** If a folder is found in place of the website votes file, it is refused cleanly (nothing is read) instead of causing an error.
- **Security: analysis by Astra.** A booby-trapped video can no longer slip fake fields (quote, source…) into Astra's facts: only the expected information is kept, and a fact from Astra is only validated by the transcription or by web research. Codex and PowerShell are only looked for in their real locations (never a fake program dropped in a folder). An all-Astra batch no longer wakes Qwen because of a video description.

## 0.9.0 — 18/12/2026

### What's new
- **Guided first launch**: Argoveil looks at your PC (graphics card, memory, processor, disk space), without sending anything over the internet, and suggests the **Full** version (video analysis, plus everything the light one does) or the **Light** version (search and verification, without videos). A PC that is too weak only gets the light one, with the reason. Then you choose **Keep it at home** or **Shared base**. Both choices can be changed in Settings.
- **Light version** for a PC without a graphics card: it reads and searches the shared base (by words and by meaning, on the processor) and can help verify facts (slow, about 10 minutes per fact, from 4 GB of free memory). The verification AI (Qwen3-4B, 2.5 GB) is downloaded when you choose the shared base.
- **A shared base that grows with you**: with “Shared base”, Argoveil registers by itself, shares your verified facts and helps verify. With “Keep it at home”, nothing leaves and the shared base is not read. Tasks are distributed according to the machine (text or video).
- **See what has been shared** (read only): the latest facts sent, and those that will leave on the next run, with the reason for those that stay with you.
- **Simpler screen**: a small “Working” / “Paused” button at the top right, and a single search bar that looks in your base and in the shared base, showing where each fact comes from.
- **Argoveil only works while its window is open** (you can minimise it). Window closed for 90 s: pause, and the model is released. No more hidden start with Windows.
- **Fewer losses**: sending to the shared base neither loses nor duplicates any fact; if the server is restored, your PC starts again cleanly from zero; synchronisation no longer misses any validated fact.

### Security and privacy
- **Nothing private leaves.** A fact is only shared if its source is a **public** page or video, read again without signing in, with the exact sentence that supports the fact. What stays with you: unlisted or private videos, documents, sharing links, local links or links with a token, and any fact containing an email, phone number, private address, personal path, token or account name. Only known public sites are accepted (official sites, YouTube, wikis, GitHub/GitLab repositories on a branch or a tag). Links are cleaned.
- **Modified invitation refused**: the address must be the one in `app\version.json`.
- **No PDF** for shared base tasks. Your personal base does not change.
- **Local AI engine protected** by a random key, with a memory cap; if it cannot be locked down, it does not start.
- **Shared base server, no more reading without a key** (this also applies to PCs on 0.8.x: they no longer receive the shared base without a key, but their updates through GitHub keep working).
- **One person = one vote**: several keys from the same network count as one; a fact is only validated with two pieces of evidence from two different sites and the opinion of a trusted verifier. Votes given on the website no longer decide anything.
- **A false fact no longer gets through**: the server itself reads every source and every piece of evidence again, finds the exact quote, and refuses videos as the only evidence, unpublished project pages and non-canonical addresses. Caps per key, per network and overall against flooding, 30-day limit, expiry of proposals that are not processed.
- **Hardened server**: the coordinator and the website run under two separate accounts (a compromised website can read neither the base nor the keys), locked-down services, Caddy administration turned off, SSH restricted to your address, fail2ban.

### For those who host the shared server
- **Caddy 2.8 or later is required**: the installer replaces Ubuntu's Caddy (2.6.2) with the one from Caddy's official repository (signed key). It only overwrites the active configuration if `caddy validate` succeeds.
- **Migrations are automatic** the first time the coordinator starts (key roles, publication numbers, addresses, old proposals read again, generation identifier). A key without a known role gets `verifier`: give `tout` to the owner's invitation (`chef.py … role NOM tout`).
- **Make a backup first** and follow `chef/vps/README.md`, section “Migration d'un serveur déjà installé (0.8.9 → 0.9.0)” (in French, rollback included). After restoring any backup: `chef.py DOSSIER generation nouvelle`.
- Technical details of each check: `docs/TECHNIQUE.md` (in French).

## 0.8.9 (17 December 2026)

- **Safer shared base** (security audit done with Codex and Gemini): the server limits connections, wrong keys and bursts of reads; a slow evidence page can no longer block validations; only public fields go out, without private data.
- **Your PC is better protected**: Argoveil only sends your key to the official address of the shared base; it refuses a booby-trapped response (too big, malformed, dubious links); pages read on the web can no longer target your local network.
- **Stricter validation**: it now takes 2 pieces of evidence read again by the server, one of them official. An “It's right” given on the website without evidence never validates a fact on its own anymore (the team reads it again); evidence that redirects to another site is refused.
- **Backups**: `chef/vps/sauvegarder.sh` and `argoveil-sauvegarde.timer` copy the base every night (14 archives kept).
- **Nothing gets lost**: if the daily limit is reached, your facts to share stay on your PC and leave the next day.
- **Automatic verifier for servers** (`chef/vps/verificateur`): a small model on the processor gives the 2nd opinion on facts in the shared base, with search by meaning, within processor and memory caps.

## 0.8.8 (17 December 2026)

- **One-click updates**: every 6 hours, Argoveil checks whether a new version exists, downloads and checks it by itself, then tells you with a Windows notification. One click on “Install now” (or on “Install and restart” in Argoveil) installs it without a window, and Argoveil reopens by itself with your data. No need to reopen it from the Start menu anymore.

## 0.8.7 (17 December 2026)

- **Base server better protected**: public read access is limited to 30 requests per minute per internet address. An invitation allows 300 facts sent per day, unless the person running the server grants more (`chef.py DOSSIER limite NOM N`).

## 0.8.6 (17 December 2026)

- **The shared base is online**: Argoveil receives it by itself, without an invitation, if you keep the choice “My base + the shared base”. Only facts validated by several people arrive.

## 0.8.5 (17 December 2026)

- **Choice of base** in “My topics”: “My base + the shared base” or “Only my base”. Your search and your AI follow this choice.
- **Shared base without an invitation**: Argoveil receives the validated facts of the shared base as soon as it is online, read only. Nothing of yours leaves, only the number of the last fact received. With “Only my base”, Argoveil does not contact it.
- Base server: public read access at `/lecture`, without a key; a fact containing private data never goes out.

## 0.8.4 (17 December 2026)

- **Shared base on a rented server**: one-command installation for Ubuntu 24.04 (`chef/vps/`). The star website and the base server move to https, with an automatic certificate; the rest of the server is closed. Nothing changes in the software itself.

## 0.8.3 (17 December 2026)

- **Verify from the website, with nothing to install**: on the shared base website, each pending fact shows its evidence and two buttons, “It's right” and “It's wrong”. An invited person reads the page, then gives their opinion. It counts like a volunteer's, and the fact changes state within the hour.
- Your opinion on your own facts does not count, and the same opinion is never counted twice.

## 0.8.2 (17 December 2026)

- **Your verification counts**: a shared fact leaves with its evidence (the page and the sentence that proves it). The shared base server reads the page again; if the sentence is there, your verification counts as the 1st opinion. With an official source, a single other person is enough to validate it.
- Evidence the server cannot find again (the page changed) is not counted: the fact then waits for two other people, as before.

## 0.8.1 (17 December 2026)

- **The shared base website** shows its stars: validated facts, and separately those still waiting for someone else's verification, marked “Waiting for validation”.
- **Categories**: a shared fact keeps the category chosen on your side. Facts from the shared base go into the right categories of the sky, in your Argoveil and on the website.

## 0.8.0 (17 December 2026)

- **New: the shared base opens, by invitation.** In **My topics**, paste the invitation file you received to join it.
- **You choose what leaves**: the list of your verified facts is shown with their evidence and the sentence that proves them. You tick, you share. Only the fact, its video and its source leave; nothing from your documents, your topics or your settings. What you do not tick is not suggested again.
- **Other people verify again** each shared fact before it enters the shared base. Nobody verifies their own facts.
- **Facts validated by others** arrive in **Knowledge** and in your connected AI, marked “shared base”.
- **“I help the shared base”**: when your topics and your videos are done, your computer verifies a few facts for everyone. It stops as soon as you play.
- You can leave the shared base whenever you want; the facts already received stay.

## 0.7.9 (17 December 2026)

- **Licence**: Argoveil is under the GPL-3.0 licence (`LICENSE` file).
- **Updates**: the repository becomes public; Argoveil can now offer you new versions itself (nothing is installed without your click).

## 0.7.8 (17 December 2026)

- **Faster**: choosing the next step takes 1.4 s instead of 5 s (settings are no longer read 15,000 times). The video engine no longer waits 60 s for nothing at the end of a batch.
- **Fewer web requests**: a page already read is not downloaded again during a re-verification, an identical search made less than 10 minutes ago is reused, and when the search engine says “too many requests”, everyone waits only once.
- **Clearer**: the “Help” window can be closed; the first launch only shows your topics; “Qwen” becomes “your local AI”; connecting another AI is described as optional; the two areas of the Home page are explained.
- **Messages**: when you add a video or save, or when Argoveil is stopped, the message now clearly says what to do; download sizes are the same everywhere; better labels for screen readers.

## 0.7.7 (17 December 2026)

- **Fixed**: some YouTube videos failed to download, because the component that solves YouTube's challenges was too old for yt-dlp, the download tool. It moves to 0.9.0, and the engine check now covers this point.
- **Fixed**: a video put back in the queue is no longer marked as failed because of an old report.
- **Faster**: deep research only runs its 2nd search if the 1st settled nothing. Half as many web requests for a fact that is quickly proven.
- **Improved**: facts that mention a version or a year are reviewed every 30 days instead of 90.

## 0.7.6 (17 December 2026)

- **Fixed**: the “pause” and “resume” commands sent by a tool worked, but sometimes answered with a dropped connection. Argoveil now reads the whole request before answering.

## 0.7.5 (17 December 2026)

- **New**: deep research also picks up “In conflict” facts, and “Not verified” ones for which no page had been found, after the “Likely” ones. More sources to settle a conflict, a second chance for a fact that was poorly searched. A fact still without a conclusion waits a month before a new try.
- Opinions, adverts and errors in reading the video are not picked up: the web cannot verify them.

## 0.7.4 (17 December 2026)

- **Security**: only the Argoveil window opened by your Windows account can read your base. If another account on the same PC starts Argoveil, it has its own copy, on another port, and does not see yours.
- **Fixed**: with two NVIDIA cards, Argoveil uses the card it chose everywhere.
- **Fixed**: if the engine folder on C: is refused, Argoveil uses a folder in your profile instead.
- **Fixed**: before the big download, Argoveil checks that all the files are still online, instead of finding out after several gigabytes.
- **Fixed**: “Test my machine again” really redoes all the measurements.
- **Fixed**: the pause during a game reads the graphics card in a way that works in every Windows language.
- **Changed**: the sizes announced are the real ones: 11 to 18 GB to download, 17 to 24 GB of space depending on your card.
- **Good to know**: after this update, close then reopen the Argoveil window.

## 0.7.3 (17 December 2026)

- **New**: if a video engine file disappears (often the antivirus), Argoveil notices it and offers a “Repair” button.
- **New**: a “Need help?” card in Settings, and the “?” button is now called “Help”.
- **Changed**: clearer words: “My topics” instead of “My goals”, “AI instructions” instead of “Skills”, “Request no. 11” instead of “D011”.
- **Fixed**: an internet outage during the big download no longer needs a manual restart: Argoveil tries again up to 5 times and resumes where it was.
- **Fixed**: the uninstaller correctly reads an engine folder whose name has accents, offers to delete a half-installed engine and says what could not be removed.
- **Fixed**: a YouTube outage was taken for “no result” and a channel could be forgotten forever. Argoveil now tries again an hour later, and reviews unknown channels every 30 days.

## 0.7.2 (17 December 2026)

- **New**: before the big download, Argoveil checks your graphics card and clearly says what is wrong: no NVIDIA card, driver missing or too old, card too small or too old. Nothing heavy is downloaded for nothing.
- **New**: on an empty base, the Home page offers “Add your first video”.
- **New**: an [installation help page](docs/AIDE_INSTALLATION.en.md) for the Windows warning, the antivirus and the Visual C++ component.
- **Fixed**: if the video engine failed while loading, Argoveil could restart the same video endlessly. It now tries three times, then waits.
- **Fixed**: the video, its sound and its pictures stayed on the disk after the analysis. They are deleted once the analysis is stored, and the disk no longer fills up.
- **Fixed**: when web search is saturated, Argoveil waits a little then tries again, instead of leaving information unverified.

## 0.7.1 (17 December 2026)

- **New**: during installation, a (ticked) box starts Argoveil when Windows starts. It then works without opening its window. To remove it: reinstall with the box unticked, or remove “Argoveil” from the Windows startup apps.

## 0.7.0 (17 December 2026)

- **New**: the “Ask” page. Ask a question on any topic. Argoveil reads several pages, compares them, asks you up to three questions if useful, then gives you the solution it chooses for you, the other solutions, and the sources.
- **New**: when a page explains everything, the answer contains a sheet to follow (what you need, then the steps).
- **New**: for topics where a mistake can hurt or cost a lot, it looks for official sites first and warns you when it finds none.
- **New**: your connected AI can start a request, ask you the questions and read you the answer.
- **Changed**: before analysing a new video, even one requested first, Argoveil finishes everything else: verifications, deep research, GitHub projects to follow, old information to review and stars to place.
- **Added**: a page to support the project. Donations are not open yet.
- **Fixed**: a model was missing from the list of licences.

## 0.6.0 (17 December 2026)

- **New**: the knowledge sky is arranged by broad categories (Video games, Artificial intelligence, 3D creation…). The PC's AI files each piece of information according to what it says.
- **New**: the “Skills” tab. Paste the address of a skill on GitHub: Argoveil reads it without installing it, explains what it is for and points out what needs attention.
- **New**: Argoveil also reads your Word, Excel, PowerPoint, PDF and text files. They stay on your PC.
- **New**: in Settings, back up and restore all your data.
- **New**: “Report a problem” prepares a report that you read before sending it yourself.
- **New**: search puts the most useful answers first. A small 0.6 GB model must be downloaded in Settings.
- **Changed**: “Resume” restarts the work right away. The delay is now only used after a game.
- **Fixed**: at the end of the explanation (“?” button), the list of topics covered the settings.
- **Removed**: Context7, and Stack Overflow as a source.

## 0.5.0 (17 December 2026)

- **New**: the knowledge sky is redone. The list of topics is on the left; moving the mouse over a topic lights up its part of the sky, clicking brings it closer and shows its subtopics.
- **New**: the stars are arranged by meaning. A line links two pieces of information that are really close, and a chosen star shows its neighbours.
- **New**: the PC's AI finds and names the subtopics. New information takes its place by itself, without moving the rest.
- **Added**: a “See more” button in the results. Before, only the first 30 were visible.
- **Fixed**: on the Home page, the lines of the work in progress were cut off. They are now complete.

## 0.4.5 (17 December 2026)

- **Fixed**: Argoveil used more and more memory. On the test PC, memory in use went from 29 to 19 GB during verification, and it no longer climbs.

## 0.4.4 (17 December 2026)

- **Internal**: videos can go ahead of everything else in the queue. There is no button in the window yet.

## 0.4.3 (17 December 2026)

- **Added**: Modrinth project pages are used as a source for Minecraft plugins (compatible versions, update date, licence).

## 0.4.2 (17 December 2026)

- **Fixed**: some information taken from tables on web pages was too short to be understood on its own. It is now written in full sentences.

## 0.4.1 (16 December 2026)

- **Added**: the Home page shows the work step by step, with what is left to do.
- **Added**: you can choose the video engine's folder, not only the disk.
- **Fixed**: an update cut short by the PC shutting down finishes the next time Windows opens.

## 0.4.0 (16 December 2026)

- **Added**: a single program installs Argoveil, then the video engine and the AIs suited to the graphics card. The download resumes after an interruption.
- **Fixed**: a badly coded web page could block verification.

## 0.3.0 (16 December 2026)

- **Added**: the logo, and topics that each person writes themselves.
- **Added**: the person's AI can read the base and ask for research, with their consent.
- **Added**: a new presentation page.

## 0.2.2 (16 December 2026)

- **Improved**: the “Knowledge” page and its sky of stars are redone.

## 0.2.1 (16 December 2026)

- **Fixed**: a question put to the base no longer goes out in full on the internet, only keywords do.
- **Fixed**: “179%” and “$179” are no longer confused.
- **Fixed**: when a page sends you to another site, the destination site is the one that counts.
- **Fixed**: an old price is no longer confirmed again without checking whether the page still gives it as current.
- **Fixed**: after a pause, information already verified enters the base as soon as work resumes.
- **Fixed**: two topics looking for the same notion no longer overwrite each other.

## 0.2.0 (16 December 2026)

- **Added**: the first installer, without the video engine.
- **Added**: the knowledge sky, the update notice and the tracking of GitHub projects.

<div align="center">

# Quest Companion

### Don't just visit a city. Play it.

**An AI companion that turns Taipei, Tokyo, or any city you search for, into real-world quests, and gets to know you with every answer.**

Human–AI Interaction & Collaboration (CSIE 5648), National Taiwan University · Team 6 · 2026

[Why it is special](#what-makes-it-special) · [Quick start](#quick-start) · [5-minute demo](#five-minute-demo) · [Your interests](#as-niche-as-you-are) · [Tour](#a-tour-of-the-app) · [Developer Mode](#developer-mode) · [How it works](#how-it-works) · [Evaluation](#evaluation) · [Beta: any city](#beta-any-other-city) · [Settings](#settings) · [Troubleshooting](#troubleshooting) · [Privacy](#privacy)

<img src="docs/images/hero.jpg" width="900" alt="Four screens of the app: the quest board, an open mission, an active mission and the passport">

</div>

You have a free afternoon in Taipei. You could follow the same top-ten list as everyone else. Or you could stand under a temple
roof hunting for its strangest carving, ask a night-market vendor which sauce they would choose, and go home with a passport full of
stamps that nobody else has.

**Quest Companion writes that afternoon for you.** Tell it what you love, no matter how niche or specific, from *night markets* to *that
one video game set in Taiwan*, and it deals you six small quests in real places, each with a
story, steps to follow and local tips. Take the ones you like, turn down the rest, and say why. It listens: every answer makes the
next six a little more *you*.

## What makes it special

- 🎯 **It gets your niche.** Not "Culture", but *Edward Yang films*, *hand-drip coffee* or *that one video game*. Type anything; there
  is no list to choose from. [See real examples](#as-niche-as-you-are).
- 🔄 **One loop, one memory.** Planner, local guide, missions and passport are not separate tools. They share the same picture of you:
  a quest you decline, a question you ask the guide and a rating you give can all shape the next board.
- 🫧 **Preferences you can see.** What it learns is a set of [interest bubbles](#interest-bubbles), not a hidden profile. Keep, drop or add
  them, and undo your answers.
- 🧭 **It knows you, and still surprises you.** Each board mixes three safe bets, two tests and one idea from outside your interests.
- 🌧️ **"Not today" is not "never".** *Too tired* or *raining* only changes today's quests. *Not interested* changes what it thinks you like.
- 🗺️ **Checked by code, not by trust.** Places are looked up on a real map, and rain, budget and distance are rules the AI cannot skip.
- 🗣️ **It gets you talking to people.** *Speak local* quests send you to order, ask or chat in Mandarin or Japanese, with phrase cards the app
  can read aloud. You decide how social you feel today, and a quiet day has none.
- 🏅 **Something to show for it.** Each finished quest earns a stamp drawn for you, next to your photos and Bronze, Silver and Gold trophies, all designed to give you a sense of achievement.
- 👆 **Easy to use.** Say what you like once, then simply accept or decline or naturally interact with the guide. No long forms and no prompts to write.
- 📈 **Built to grow.** However many bubbles you collect, the AI is sent only five per board, so requests stay small. A new
  interest needs no new code, any city can be searched for, and a new learning method is one Python file.

**Compared with what you may use today:**

| A travel list or a chatbot | Quest Companion |
|---|---|
| tells you what to **see** | gives you something to **do** there: look closer, taste, ask, take the photo |
| waits for the right question | brings the ideas to you |
| can suggest a place that does not exist | checks the map, and says when a location is only approximate |
| keeps its reasons to itself | explains every quest, and opens its whole "brain" in [Developer Mode](#developer-mode) |

## Quick start

You need **git**, **Python 3.11**, **Node.js 22.12 or newer**, and an **OpenRouter API key**.

**1. Install**

```bash
git clone -b delivery https://github.com/gmanty23/quest-app.git
cd quest-app

python3.11 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r backend/requirements.lock

cp .env.example backend/.env         # Windows: copy .env.example backend\.env
cd frontend && npm install && cd ..
```

With conda: `conda create -n quest python=3.11 -y && conda activate quest` replaces the two `venv` lines.

**2. Paste the key** into `backend/.env`. Everything else is already set for the full app.

```
OPENROUTER_API_KEY=your-key-here
```

**3. Run it** in two terminals

```bash
# terminal 1 (with the Python environment active)
cd backend
uvicorn app.main:app --port 8000
```

```bash
# terminal 2
cd frontend
npm run dev
```

**4. Open http://localhost:5173**

> [!NOTE]
> The **first board takes about 45 to 80 seconds**: the app searches for sources, the AI writes 12 quests, and code checks each
> place. After that, the next board is prepared while you read, so Refresh is instant if your situation has not changed.

> [!TIP]
> **No key?** Set `LLM_MOCK=1` and `GEO_MOCK=1` in `backend/.env` and restart the backend. The whole app then runs offline and
> free, with ready-made quests instead of AI. A badge on the board says so.

## Five-minute demo

1. Choose **Taipei** and type `street food, night markets, indie music and old temples`. Press **Start exploring**.
2. When the board appears, press **I'm near…** and choose *Longshan Temple*, so the app can measure distances.
3. Open **Story & mission** on a card, then press **ⓘ** to see why it was chosen and what was checked.
4. **Accept** one quest. **Decline** another with *Too far*, and a third with *Not interested*.
5. Press the **wrench** 🔧 and open **Activity**. *Too far* only added a limit; *Not interested* changed an interest.
6. In **Active Missions**, open the **Field Notes** (book button) and ask the guide a question. If it reveals a new interest, a suggestion appears in **Trip DNA**.
7. Press **Complete Mission**, give it some stars, and see your new stamp in **Passport**.
8. Press **Refresh** for a board that uses everything you just told it.

## As niche as you are

Most travel apps ask you to tick *Food*, *Culture* or *Nature*. Here an interest can be anything you can say in a few words: a video
game set in the city, hand-drip coffee, a director's films, self-published comics. There is no fixed list.
The app searches for sources about that interest **in this city**, and the AI turns what it finds into something to do.

Real quests the app wrote in our tests:

| Interest | Quest |
|---|---|
| *Detention* (video game) | **Read the White Terror cells**: walk the former military prison behind the game's martial-law dread |
| Edward Yang films | **Trace Ah-lung's shop on Dihua**: find the cloth-merchant street of *Taipei Story* |
| Jimmy Liao picture books | **Find Jimmy's murals at Nangang**: follow his characters through a metro station |
| Zines & small press | **Read the mini-comics at Mangasick**: choose a self-published comic from the shelves |
| Quiet cafés (Tokyo) | **Order the aged coffee at L'Ambre**: ask which aged beans they would serve black |

How these interests are stored, tested and suggested is explained in [Interest bubbles](#interest-bubbles).

## A tour of the app

### 1. Start

Pick a city, then type or say what you like and what you want to avoid. You do this only once.

<img src="docs/images/start.jpg" width="440" alt="Choosing a city and typing interests">

### 2. Quests: the board

| Label | Cards | Meaning |
|---|---|---|
| **Exploit** | 3 | built from your favourite interests |
| **Probe** | 2 | tests an interest the app is unsure about |
| **Something new** | 1 | an idea outside your interests |

- Each card shows **about how long it takes**, including the trip there once you have set where you are.
- **🗣 Speak local** marks a quest where you talk to someone. Your social battery sets the limit: none for Observer, one for Explorer,
  two for Connector.
- **Story & mission** writes the full quest: the story, the steps, sources and a photo of the place.
- **Accept** moves it to Active Missions. **Decline** asks for a reason.
- **I'm near…** sets where you are, so distances are real. The map button shows the quests on a map.
- **ⓘ Why this quest?** lists the interests behind it, the checks it passed and the fit estimate.
- **Replan** tells the app your situation: raining, tired, shopping, or anything you type.
- **Refresh** shows a new board. **Undo** appears after each answer.

<img src="docs/images/quests.jpg" width="900" alt="An open mission, the Why this quest sheet, the decline reasons and the Replan sheet">

### 3. Active Missions

- **Steps** are ticked with a photo, BeReal-style: first the view, then your face. Each step suggests a fun shot.
- **Field Notes** (book button) has background, hints and local manners, with useful phrases, which the app can read aloud, when the quest involves talking.
  You can ask the guide your own question, and what you ask can suggest [new interest bubbles](#where-bubbles-come-from).
- A **timer** shows how long you have been on the quest.
- **Complete Mission** asks for a rating and a note. Both teach the app.

<img src="docs/images/missions.jpg" width="900" alt="An active mission, its steps, its Field Notes and the rating dialog">

Your step photos never leave your computer.

### 4. Passport

Every completed mission earns a **stamp drawn by AI**, and the stamps of one trip share a style. Passport also has a photo gallery, trophies with
Bronze, Silver and Gold levels, such as *Quest Hunter*, *Speedrunner*, *Shutterbug* and *Local Tongue* (for Speak local quests), and **Finish trip**, which shows a recap.

### 5. Trip DNA

This is what the app knows about you, and you can change it. [How interests are found and suggested](#interest-bubbles).

- **Interests**: keep ✓ or drop × a suggestion, restore an avoided one, or type new ones.
- **Social battery**: Observer, Explorer or Connector. Quests that need more social energy are removed.
- **How far will you go?** From your neighbourhood to a day trip.
- **How quickly should the app adapt to you?** Steady, Balanced or Quick.
- **Archetype**: a short portrait of you as a traveller, written by the AI.
- **Trips**: start a new one or go back to an old one. Your interests come with you.

<img src="docs/images/profile.jpg" width="440" alt="Passport and Trip DNA">

## Developer Mode

Press the **wrench** 🔧 at the top right of any screen. It shows what the AI believes, what it did and what it cost.
Use **Simple** for plain words or **Technical** for the numbers and ids.

<img src="docs/images/developer.jpg" width="900" alt="The five tabs of Developer Mode">

| Tab | What you can see or do |
|---|---|
| **Overview** | **change the learning method**; see how many quests were written, checked and shown |
| **Interests** | how much the app thinks you like each interest, and how much evidence it has |
| **Last board** | why each quest was chosen, the sources the AI was given, and every quest the checks removed, with the reason |
| **Activity** | everything that happened, with each effect under its cause |
| **System** | undo, reset, AI stamps on or off, models in use, budget, cost per type of call, prompt versions |

The learning methods you can choose are explained in [How the learners work](#how-the-learners-work).

**A quick experiment.** Accept a quest, then open *Interests*: its interest has moved, and *Activity* shows by how much. Now
decline another quest with "Too far": no interest moves.

## How it works

**The AI writes, code decides.** The AI handles language. Memory, rules, distances, place checks and the default learning method are ordinary code.

### The loop

<img src="docs/images/architecture.png" width="900" alt="Architecture: outside services feed the backend loop of context, write, verify, learner, critic and update, connected to the frontend screens">

**Colours:** red = the AI model, green = the learning method, yellow = what you see and what the app remembers, white = ordinary code or an outside service.

**How the AI is kept under control.** Code fixes the order of the steps; the AI never decides what happens next.

1. **Context.** Code picks your 3 favourite interests, 2 uncertain ones and today's limits, and finds sources on Wikipedia. The AI gets only what it needs.
2. **Write.** The AI writes 12 short quests from those sources, in a fixed format.
3. **Verify.** Code checks the rules, looks each place up on the map and measures the distance. If too few quests pass, the AI gets one retry and is told what was dropped and why.
4. **Learner.** The learning method picks 3 safe quests and 2 tests. Code adds 1 new idea.
5. **Critic.** Your answer is sorted: is it about your **taste**, or only about **today**?
6. **Update.** Only taste changes the interest scores: the liking θ and the evidence v. "Too tired" becomes a limit for the next board.

Everything is saved as events, so answers can be undone one by one, latest first, and the next board starts from the new state. The other screens feed
the same memory: interests typed in **Trip DNA**, and missions opened, questions asked and ratings given in **Mission** and **Passport**.
**Developer Mode** shows every step.

### Interest bubbles

Each interest is a **bubble** in **Trip DNA**. Bubbles are what the app learns about, and what every board is drawn from.

<img src="docs/images/interests.jpg" width="900" alt="Typing niche interests, the first quest made from one of them, the interest bubbles with four suggestions in Trip DNA, and the liking and evidence of each in Developer Mode">

*Left to right: what you type · a quest made from it · your bubbles, where a dashed outline means a suggestion · what the app believes, in Developer Mode.*

**Each interest has two numbers:** how much the app thinks you like it, and how much evidence it has. So it knows the
difference between "you dislike this" and "I have not asked yet". You can see both in [Developer Mode](#developer-mode).

**Every board is a sample of your bubbles.** For each new board, code picks **5 of them**: the **3 you like most** and the **2 it knows
least about**. The AI writes quests for those five, plus ideas from outside your list. So the board uses what it knows, and
also asks about what it does not.

**Every answer changes the bubbles**, and so the next sample.

<details>
<summary><b>See it step by step in a real session</b></summary>

This is the session in the pictures:

| What the traveller did | What changed |
|---|---|
| typed five interests | five bubbles, all with the same high liking (θ = 0.80) and no answers yet |
| **accepted** the *Taipei Story* and zine quests | *Edward Yang Films* and *Indie Zines* went **up** to 0.89 |
| **declined** the old mansion quest: "Not interested" | *Historic Mansions* went **down** to 0.54 |
| nothing: the AI looked at these answers by itself | it **suggested** *Taiwanese New Cinema* ("Because you like Edward Yang Films") and *Alternative Art Spaces* ("Because you like Indie Zines") |
| **accepted the surprise**, a craft beer quest | a new bubble, *Craft Beer*, at 0.17; more suggestions followed |

A suggestion starts at 0: the app has no opinion until you keep it or answer a quest about it. "Too far" or "Raining" would have
changed no bubble at all.

</details>

### Where bubbles come from

You do not have to know it all on day one. The list grows from what you type, your answers, your questions to the guide, your notes, and the app's own tests, surprises and suggestions.

<details>
<summary><b>The seven sources, one by one</b></summary>

| Source | What happens |
|---|---|
| **You say it** | type or speak freely; the AI splits your text into short interests. "No crowded malls" works too, as something to avoid |
| **You answer quests** | accepting, declining and rating change the liking of the interests behind each quest |
| **It tests** | 2 of the 6 quests try interests it is least sure about, so it does not repeat your favourites forever |
| **It surprises you** | 1 of the 6 comes from outside your interests. Like it, and a new interest is added |
| **It suggests** | every few answers, the AI reads what you did and proposes up to 2 new interests |
| **You ask the guide** | during a quest, you can ask your own question in its **Field Notes**. If the question reveals a new interest, it becomes a suggested bubble. Asking *"Who carved these puppets?"* could suggest *Puppet carving* |
| **You write a note** | what you write when you finish a quest is read the same way. The stars you give also change the bubbles behind that quest |

</details>

<details>
<summary><b>Keeping, dropping and merging suggestions</b></summary>

**You have the last word on suggestions.** They appear in Trip DNA with a reason, such as *"Because you like old temples"*. Press ✓ to
keep one or × to drop it. If you do neither, the app may test it with a quest. Dropping is not a dislike; it only removes the interest.

**It keeps the list tidy.** "Night markets" and "evening street markets" become one interest, related ones are linked, and all are
grouped by theme. The theme only organises the list: the app learns about *Edward Yang films*, not about "Culture".

</details>

### How the learners work

A **learner** is the part that gets to know you. It does three things, again and again:

1. **Score.** It gives every checked quest a *fit estimate*: how likely you are to want it.
2. **Choose.** It picks 3 quests with a high score, and 2 that would teach it the most.
3. **Update.** It learns from your answer, then starts again.

**The default is a bandit.** The name comes from slot machines: you want to play the best one, but you only find it by trying others
too. Here, each bubble keeps its **liking** and its **evidence**, and the learner balances using what it knows with finding out more.
It is plain code: free, instant, and you can read every number in Developer Mode.

**It learns only from taste:**

| Your answer | What the learner hears |
|---|---|
| Accept, or save to your preferences | yes (1) |
| 1 to 5 stars | from no (0) to yes (1) |
| "Not interested" | no (0) |
| "Too tired", "Too far", "Raining", "Too expensive" | nothing: it becomes a limit for today |

<details>
<summary><b>The maths, with an example</b></summary>

For a quest about *k* bubbles, each with liking θ and evidence v:

```
fit estimate   p = σ( average of θ )              σ turns it into 0 to 1
uncertainty    u = √( sum of (1/k)² / v )         high with little evidence
test value     4·p·(1 − p)·u                      high for an unsure guess
update         θ ← θ + η·(answer − p)/k − λ·θ/k   surprises move it more
               v ← v + 1/k²                       one more piece of evidence
```

**Example, from the real session above.** You typed *Edward Yang films*, so θ = 0.80 and the fit is σ(0.80) = 69 %. You **accept**: the answer is
1, a little better than expected, so θ rises to 0.89. Had you said **"not interested"**, the answer would be 0, much worse than expected,
so θ would fall further, to 0.54.

η is how fast it learns: 0.25, 0.35 or 0.50. You set it in Trip DNA with *How quickly should the app adapt to you?* λ = 0.02 slowly
pulls old opinions back to neutral.

</details>

<details>
<summary><b>All the learning methods, and how to switch</b></summary>

Choose one in **Developer Mode → Overview**. It applies from the next board and keeps what was learned so far. All of them see the same
quests and the same answers, so they can be compared fairly.

| Method | In one line |
|---|---|
| **Active learning: uncertainty** (default, [won the trials](docs/EVALUATION.md#appendix-e-how-the-learning-methods-work)) | learns a liking per interest; tests what it can predict least |
| Bandit | the same learning; tests quests with good chances and little evidence |
| Active learning: Thompson, random, no exploration | the same learning with other ways to choose the tests |
| Bandit with pair likings | also learns that two interests work well together |
| Few-shot | an AI model predicts your answer from similar past ones |
| Chain of thoughts | as few-shot, but the AI reasons about you first; the reasoning is shown in *Last board* |
| Fusion | starts with the AI's guess and moves to the bandit as evidence grows |
| Direct prompting | a chatbot-style baseline: the AI reads your whole history |
| Controls: static prior, random, no learning | for comparison; they do not learn |

**Why so many?** There are three families. The **bandits** count: cheap, and easy to explain. The **AI learners** read your past answers
and can notice links between interests, but need an extra AI call for every board. **Fusion** combines both.

More formulas, and how to add a method in one file: [docs/LEARNING_METHODS.md](docs/LEARNING_METHODS.md).

</details>

### Under the hood

<details>
<summary><b>Built with</b></summary>

| Part | Built with |
|---|---|
| App | React, TypeScript, Vite, Tailwind |
| Server | Python, FastAPI, Pydantic |
| Quest cards and missions | GPT-5.6 Terra, through OpenRouter |
| Smaller AI tasks | Gemini 3.8 Flash |
| Stamps | Gemini 3.1 Flash Lite Image |
| Places and sources | OpenStreetMap (Photon, Nominatim) and Wikipedia |

</details>

<details>
<summary><b>What is in each folder</b></summary>

```
backend/app/        server: board pipeline, checks, AI client, events, prompts/
backend/learners/   the learning methods, one file each
backend/tests/      server tests
backend/scripts/    city builder and evaluation scripts
frontend/src/       the app
data/cities/        Taipei and Tokyo
data/custom_cities/ cities you added with the search (created by the app)
eval/               simulated travellers that compare the learning methods
docs/               architecture, learning methods, prompts
```

</details>

<details>
<summary><b>The cities: two prepared by hand, and any other one</b></summary>

**Any other city (experimental).** Type its name under *Any other city*, or in *Create New Trip → Another city…*, and pick the right
place among its namesakes. The app then builds the city's file by itself, with no AI and no key:

| What | From |
|---|---|
| centre, map area, country | OpenStreetMap (Photon) |
| up to 40 well-known places, with photos | Wikipedia |
| a short local guide: food, etiquette, districts, safety | [Wikivoyage](https://en.wikivoyage.org), written by travellers (CC BY-SA 4.0), shortened and quoted |
| language for phrases, time zone | tables in the code and the time zone database |

It takes about 10 seconds and happens while you type your interests. The files are kept in `data/custom_cities/`. We tried ten cities with
the real AI, among them Valencia, Seoul, Cairo, Sofia and the village of El Chaltén. Nobody checked these cities by hand, so expect more
*approximate location* pins than in Taipei or Tokyo. This needs the real map (`GEO_MOCK=0`).

**Prepared by hand.** Taipei has 55 hand-picked landmarks and Tokyo 72. Each city file also holds its language and a short local guide with etiquette, which
the AI uses for tips and phrases. Quests are not limited to these landmarks.

To prepare another city by hand, add an entry to `backend/scripts/cities.json`, then run (needs internet, no AI key):

```bash
python backend/scripts/build_city.py <city> --dry-run    # preview the landmarks
python backend/scripts/build_city.py <city>              # write data/cities/<city>.json
```

Landmarks, coordinates and photos come from Wikipedia and OpenStreetMap, never from the AI. Check the file by hand afterwards.

</details>

**API:** while the backend runs, every call is listed at http://localhost:8000/docs.

More: [architecture](docs/ARCHITECTURE.md) · [learning methods](docs/LEARNING_METHODS.md) · [prompts](docs/PROMPTS.md)

## Evaluation

We tested whether the AI and the learner *work*, with fixed test cases and simulated travellers whose true preferences we know.
The full write-up, with all 15 test cases, the detailed results and every learning method explained, is in
**[docs/EVALUATION.md](docs/EVALUATION.md)**.

| | Question | Result |
|---|---|---|
| **1** | Do research and code checks write better quests than the same AI with a plain prompt? | Safer: 4 % of quests break a hard rule (rain, distance, social level), against 12 %; twice as many facts backed by a source. But 2.4 times slower and 3 times as expensive per board. |
| **2** | Which method learns your preferences best? | A separate learner beats an AI that reads your whole history: 83 % of safe bets accepted with fusion and 77–80 % with the bandits, against 70–73 % with the AI alone and 68 % without learning (ceiling 85 %). |
| **3** | Must "not today" be kept apart from "not interested"? | Yes. Without the split the learner ends up avoiding 97 % of the interests a traveller truly loves; with it, 1 %. |

**No single winner.** Fusion recommends best, but needs an AI call on every board. The bandits are free, instant and close behind.
Among them, *active learning: uncertainty* wins a close call and is the default.

<img src="docs/images/evaluation/fig3_learning.png" width="800" alt="Share of safe bets accepted per method, and the true chance of acceptance over 25 boards">

## Beta: any other city

> [!WARNING]
> **Experimental.** We developed this version after the final presentation and did not have time to test whether it is stable. It is not
> part of our evaluation. For the finished app, use the version on this page.

The beta adds a city search: type any city, and the app prepares it by itself from open data (OpenStreetMap, Wikipedia, Wikivoyage).
It is on its own branch, `any-city`. Install it in a separate folder, so the main version stays as it is:

```bash
git clone -b any-city https://github.com/gmanty23/quest-app.git quest-app-any-city
cd quest-app-any-city
```

Then follow the [Quick start](#quick-start) from the Python environment on, inside this folder. It needs its own `backend/.env` with the key.
Stop the main version first, because both use the same ports.

**To try it:** on the first page, type a name under *Any other city*, press *Search* and pick the right place. If you already have a trip, use
*Create New Trip → Another city…*. This needs the real map (`GEO_MOCK=0`, already set).

## Settings

<details>
<summary><b>Show the settings and what each call costs</b></summary>

All settings are in `backend/.env`, with comments. Restart the backend after a change. The most useful ones:

| Setting | Default | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | empty | the only one you must fill in |
| `LLM_BUDGET_USD` | `10.0` | the app stops calling the AI once it has spent this much in total |
| `LLM_MOCK`, `GEO_MOCK` | `0`, `0` | `1` = simulated AI, offline places |
| `DEFAULT_LEARNER` | `al_entropy` | learning method of a new trip |
| `STAMP_ART` | `full` | `off` = no AI-drawn stamps |
| `PREGEN` | `1` | `0` = do not prepare the next board in advance; slower but cheaper |
| `RESEARCH` | `wikipedia` | `web` adds web search and today's events; `off` uses no sources |

**Cost, measured in real use:** about $0.05 to $0.06 per board, $0.02 per mission opened and $0.03 per stamp. With `PREGEN=1` a
new board is written after each answer. Developer Mode → System shows the running total.

</details>

## Troubleshooting

<details>
<summary><b>Show common problems and fixes</b></summary>

| Problem | What to do |
|---|---|
| "No OpenRouter key found" | put the key in `backend/.env` (not in `.env.example`) and restart the backend |
| "LLM budget … reached" | raise `LLM_BUDGET_USD` and restart the backend |
| The board takes long | normal for the first one, or after your situation changed; the log in terminal 1 shows each step |
| Start again from zero | Developer Mode → System → **Reset to seed**. The old history is archived, not deleted |
| Port 8000 or 5173 is busy | stop the other program. The app expects these two ports |
| The map is grey | map images need an internet connection |
| The microphone button is missing | speech input needs Chrome or Edge |

</details>

## Privacy

There are no accounts and no tracking. Your profile, answers and photos are stored in the `data/` folder on your computer.
<details>
<summary><b>Which services the app contacts</b></summary>

| To | What |
|---|---|
| OpenRouter (the AI) | your interests, situation and past answers, the text you type, and the name of the place you are near |
| Map search (Photon, Nominatim) | the city you search for, the places to look up, and the point you chose in "I'm near…" |
| Wikipedia, Wikivoyage | searches made from your interests, place names, and the city you add |
| OpenStreetMap, Wikimedia, Google Fonts | nothing about you: your browser loads map images, place photos and fonts from them, as on any website |

Speech input uses your browser's own service, which may process the audio online.

</details>

## Tests

<details>
<summary><b>Show how to run them</b></summary>

They need no key and no network.

```bash
cd backend && pytest -q                      # 954 tests
cd frontend && npm test && npm run build     # 217 tests, then a full build
```

</details>

## Known limits

- A map search confirms that a place exists, **not** its opening hours or prices. Check before you go.
- When a place is not found by name, its pin is put at the neighbourhood and marked *approximate location*.
- Cities other than Taipei and Tokyo are built automatically and not checked: sources are thinner in small towns, and a phrase can be in
  the country's main language where locals use another one.
- The AI itself labels a quest as indoor, quiet or cheap. The rules use those labels, so a wrong label can slip through.
- Fit estimates are estimates, not exact probabilities.
- The app is a prototype for one traveller on one computer: no accounts and no login. Do not put it on a public server.

The technical evaluation is in [docs/EVALUATION.md](docs/EVALUATION.md). The full report, the presentation and the supplementary materials are supplied separately.

Photos in the app and in the screenshots come from Wikimedia Commons, with the credit shown on each photo. Map data © OpenStreetMap contributors. Local guides of added cities: Wikivoyage, CC BY-SA 4.0.

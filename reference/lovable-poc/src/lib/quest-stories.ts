import { EXTRA_ART_STYLE, TRIVIA_SUBQUEST } from "./quest-state";

export type QuestStory = {
  story: string;
  details?: Record<string, string>;
};

export const QUEST_STORIES: Record<string, QuestStory> = {
  q17: { story: "Florence’s evenings extend beyond the busiest visitor streets into neighborhood bars, small music venues, and student meeting places. Follow a local recommendation, enjoy the music, and leave room for a spontaneous conversation — with a safe way home already planned.", details: { "Ask a local for their favorite neighborhood music venue": "Check tonight’s program, entry cost, and opening hours before heading over.", "Find a live set or DJ night away from the busiest tourist streets": "Respect neighbors and venue rules; the atmosphere matters more than a famous address.", "Start a conversation and plan a safe journey home": "Stay with your group, keep an eye on your drink, and choose a reliable route home." } },
  q1: {
    story: "Inspired by Assassin's Creed II, this mission bridges virtual pop culture with the dramatic reality of the 1478 Pazzi Conspiracy, when the Medici family was ambushed during High Mass inside the Duomo. Walking Ezio Auditore's route brings Florence's Renaissance verticality to life — from the seat of civic power to the elevated skyways of the ruling elite.",
    details: {
      "Find the execution spot in Piazza della Signoria": "The Pazzi conspirators were hanged here in 1478, near the Neptune fountain and Palazzo Vecchio's tower.",
      "Take a Leap of Faith photo at the Duomo": "Frame your shot between the Baptistery doors and the cathedral facade for the classic Ezio angle.",
      "Find the Vasari Corridor on Ponte Vecchio": "The private elevated skyway was built in 1565 by Giorgio Vasari so Grand Duke Cosimo I could cross the Arno unnoticed.",
      "Compare San Lorenzo with the Medici landmarks in AC2": "Separate the game’s fictional secrets from the real Medici burial places around San Lorenzo.",
      "Spot the fortified silhouette of Palazzo Vecchio": "Its crenellated tower anchors the civic skyline you recognize from the game; admire it from street level.",
      "Find the Auditore crest hidden on the palazzo wall": "In the game's lore the Auditore family crest hides in plain sight on Florentine palazzi — look up at the stone.",
      "Locate the secret blacksmith alley": "Tiny Oltrarno lanes once rang with forges; Ezio's world lives between them.",
    },
  },
  q2: {
    story: "Hidden in plain sight on the facade of Palazzo Vecchio, behind Baccio Bandinelli's Hercules and Cacus, lies L'importuno di Michelangelo — a faint profile carved into the rustic stone. Legend says Michelangelo etched it with his hands behind his back, or while being endlessly bored by an insufferable chatterbox in the piazza.",
    details: {
      [TRIVIA_SUBQUEST]: "The gate stays locked until you name who Michelangelo was carving — a debtor who never stopped talking.",
      "Mimic the expression for a selfie": "Match the profile's dour, half-lidded glare for the full Renaissance meme.",
    },
  },
  q3: {
    story: "Scattered across historic palazzi walls are tiny arched openings known as buchette del vino. Created under Cosimo I de' Medici so noble families could sell estate wine tax-free, they became vital non-contact lifelines during the Italian Plague of 1629–1631. Today the surviving windows have been revived as one of Florence's most enchanting neighborhood rituals.",
    details: {
      "Find a buchetta del vino in Santo Spirito": "The Oltrarno quarter hides the highest concentration of restored windows.",
      "Order Chianti using the audio phrase": "Say 'Un bicchiere di Chianti, per favore' through the little arched hatch.",
      "Toast a stranger": "Chianti tradition: the toast is 'Cin cin!'.",
    },
  },
  q4: {
    story: "Florence claims the invention of modern gelato through Renaissance architect Bernardo Buontalenti and Caterina de' Medici's court. Modern tourist strips are saturated with artificial, mountain-high whipped mounds — this mission teaches you to decode true artisanal craftsmanship: dull, natural colors and sunken metal canisters.",
    details: {
      "Find gelato hidden in metal pozzetti": "Pozzetti are temperature-regulated tubs hidden beneath counter lids — the gold standard of authenticity.",
      "Order a classic unmasked flavor": "Crema Buontalenti or Fior di Latte: plain names that hide nothing.",
    },
  },
  q5: {
    story: "With over 2,200 artworks across nearly 50 rooms, the Uffizi frequently induces Stendhal syndrome — and total mental fatigue. This quest is a calm, curated scavenger hunt through three distinct artistic epochs and the evolution of emotional expression from stone to canvas.",
    details: {
      "Find a Renaissance masterpiece (Botticelli)": "The Birth of Venus and Primavera hang in serene early-Renaissance grace.",
      "Find a Baroque painting (Caravaggio)": "Look for the Baroque shock of Medusa and Bacchus — light against darkness.",
      "Find a Roman marble bust": "The corridor portraits of emperors predate the paintings by 1,500 years.",
      [EXTRA_ART_STYLE]: "The Gothic extra asks for gold leaf and saints — the style that came before Botticelli.",
    },
  },
  q6: {
    story: "Cross south of the Arno into the bohemian heart of Oltrarno. Anchored by Brunelleschi's austere, unadorned church facade, Santo Spirito transforms by late afternoon into the social heart of Florence's creative and student community — an antidote to tourist crowds.",
    details: {
      "Buy a schiacciata and find a permitted lunch spot near the library": "Check posted rules and keep food off church steps; choose a permitted public seat or café.",
      "Introduce yourself to students and ask what they are studying": "Try ‘Che cosa studi?’ and let the conversation find its own rhythm.",
      "Run a soccer poll: ask locals their favorite Serie A team": "Ask ‘Qual è la tua squadra del cuore?’ and count the answers without judging rival loyalties.",
      "Take a selfie with the students (ask permission first)": "A shared memory works best when everyone is happy to be in the picture.",
      "Ask for their favorite hidden architecture spot": "Let a student recommend the arches, courtyards, or buildings they notice every day.",
    },
  },
  q7: {
    story: "Founded in 1221 by Dominican friars who cultivated medicinal herbs in their monastery garden, the Officina Profumo-Farmaceutica di Santa Maria Novella is one of the oldest continuously operating pharmacies in the world — a museum of vaulted frescoed chapels, antique distillation vials and botanical elixirs made for kings and queens.",
    details: {
      "Find the unmarked entrance": "The unmarked historic door on Via della Scala is easy to walk past — that is the point.",
      "Identify the 14th-century frescoes": "The sacristy chapels carry 14th-century frescoes above the marble counters.",
      "Smell the original 1533 Queen Catherine formula": "Acqua della Regina was created in 1533 for Caterina de' Medici's wedding to the King of France.",
    },
  },
  q8: {
    story: "Under the loggia of the Mercato del Porcellino sits Pietro Tacca's 1634 bronze wild boar, cast after a Hellenistic marble original. Florentine tradition promises that rubbing its polished snout and dropping a coin from its jaws guarantees good fortune — and your return to Florence.",
    details: {
      "Find Il Porcellino": "Look beneath the historic loggia at the entrance of the old pork market.",
      "Rub the snout": "It is polished bright by centuries of luck-seekers before you.",
      "Drop a coin through the grate": "Let the coin fall from the boar's mouth through the grate — the wish only works if the water carries it away.",
    },
  },
  q9: {
    story: "Florentine leatherworking reaches back to Roman tanners along the Arno and the medieval Arte dei Cuoiai guild. While outdoor markets sell imported tourist items, true craft survives inside tranquil cloisters and family-run Oltrarno bottegas where master artisans cut, bevel and gild by hand.",
    details: {
      "Cross the Arno to Oltrarno": "The Oltrarno workshops are a five-minute walk from Ponte Vecchio, but a world away.",
      "Find Scuola del Cuoio": "Founded after WWII to teach war orphans a trade, it still trains artisans inside Santa Croce's cloister.",
      "Ask an artisan how long a piece took to make": "Grain, stitching density and edge finishing are the tells of true handwork.",
    },
  },
  q10: {
    story: "Designed in 1869 by architect Giuseppe Poggi when Florence served briefly as Italy's capital, the panoramic terrace crowns the southern hills. From the top, the entire skyline — Brunelleschi's dome, Giotto's campanile and the Arno bridges — glows gold and terracotta at dusk.",
    details: {
      "Hike the Poggi ramps": "The Poggi ramps climb from the San Niccolò quarter — buses take the road, pilgrims take the stairs.",
      "Secure a spot 30 mins early": "The best vantage points fill fast — claim the steps half an hour before twilight.",
      "Listen to a busker without taking a photo": "Put the phone away: listening without a photo is the purest immersion.",
    },
  },
  q11: {
    story: "Florence has a near-religious relationship with ACF Fiorentina — la Viola — and with Calcio Storico Fiorentino, the brutal 16th-century football game still played on sand in Piazza Santa Croce every June. A neighborhood bar and an espresso al banco is your window into the city's real debates.",
    details: {
      "Go to a neighborhood bar away from the center": "Skip the center: the real talk happens in district bars away from tourist tracks.",
      "Order an espresso al banco": "Order standing at the counter — coffee costs half and conversation starts there.",
      "Ask the barista if they support Fiorentina (Viola)": "Ask if they support the Viola and listen to the match recap; there is only one acceptable answer.",
    },
  },
  q12: {
    story: "Designed in 1874 by Giuseppe Mengoni — architect of Milan's Galleria Vittorio Emanuele II — the San Lorenzo market is an iron-and-glass temple of Tuscan gastronomy, with a rain-safe food hall on the upper mezzanine.",
    details: {
      "Navigate to the upstairs food court": "Leave the ground-floor butchers and climb the stairs to the covered food court.",
      "Order fresh pici pasta": "Hand-rolled pici, ribollita and lampredotto are the house classics.",
      "Sit at a shared table and talk to a local": "The long communal tables make strangers into dining companions.",
    },
  },
  q13: {
    story: "Commissioned by Pope Clement VII and designed by Michelangelo in the 1520s, the Biblioteca Medicea Laurenziana is one of the supreme achievements of Mannerist architecture — a monumental staircase sculpted from pietra serena that seems to flow down like lava, defying Renaissance balance.",
    details: {
      "Enter the cloisters of San Lorenzo": "The quiet, sheltered cloister of San Lorenzo holds the library entrance.",
      "Observe the lava-like stone staircase": "The triple-flight staircase in the vestibule is the rebellious centerpiece — worth standing still for.",
      "Find the chained reading desks": "The long reading room keeps its ancient chained desks (plutei) exactly where scholars left them.",
    },
  },
  q14: {
    story: "Founded in 1733 by a Swiss family, Caffè Gilli is Florence's oldest active café, now a Belle Époque salon of polished woodwork, Murano chandeliers and grand arched windows overlooking Piazza della Repubblica.",
    details: {
      "Get a booth in Piazza della Repubblica": "Claim a corner booth with a window over the piazza.",
      "Order a thick cioccolata calda": "Thick as pudding, crowned with panna — drink it with the provided spoon.",
      "Photograph the glowing carousel outside": "The vintage carousel glows outside; rain makes its reflections double on the cobblestones.",
    },
  },
  q15: {
    story: "Carta marmorizzata is a hypnotic centuries-old craft adapted from Persian and Turkish ebru techniques: pigments floated on a viscous bath of carrageenan seaweed gel, combed into patterns, then captured by a single press of handmade paper.",
    details: {
      "Find a traditional paper shop": "The marbling workshops tuck into alleys off Borgo Santa Croce and the Oltrarno.",
      "Watch the artisan float ink on water": "Each sheet is a one-second capture of a floating design — watch the moment it lands.",
      "Ask how long the paper takes to dry": "Sheets can take days to dry fully before they are safe to bind.",
    },
  },
  q16: {
    story: "Beneath the paved floor of the Duomo lie the excavated remains of Santa Reparata, the 4th–5th century paleochristian basilica that stood here before Brunelleschi's cathedral was raised over it — 1,500-year-old mosaics, tombs and complete shelter from the rain.",
    details: {
      "Descend into the crypt": "The stone stairs drop from just inside the cathedral into the excavations.",
      "Locate the 400 AD mosaic floors": "Look for the ancient geometric floors and peacock mosaic fragments.",
      "Find Brunelleschi's tomb": "Brunelleschi's tomb is a modest stone slab in the crypt — the dome's architect lies beneath his dome.",
    },
  },
};

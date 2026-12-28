"""
promptpakete.py - Prompt-Pakete für Krea 2: Bausteine zu Licht, Atmosphäre, Kamera, Farbe, Material und mehr.

Eine Quelle für zwei Wege: Die KI holt sich Pakete mit dem Werkzeug prompt_pakete und formuliert sie passend um;
in der Bild-Werkstatt schaltet ein Klick den Satz im Prompt an und aus (umschalten). Geht es in einer Nachricht ums
Malen, hängt NemiCLI ein paar passende Bausteine an (vorschlag) – die KI muss dafür kein Werkzeug aufrufen.

Jeder Baustein ist ein ganzer englischer Satz, positiv formuliert und ohne Qualitätswörter (promptschmied: Krea 2 hat
keinen Negativ-Prompt und liest Sätze). Bausteine derselben Gruppe schließen sich aus, ebenso Tag und Nacht (ZEIT).
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from itertools import zip_longest


@dataclass(frozen=True)
class Baustein:
    name: str
    satz: str
    gruppe: str = ""             # nur einer je Gruppe
    zeit: str = ""               # "tag" oder "nacht": passt nicht zum anderen


@dataclass(frozen=True)
class Paket:
    id: str
    titel: str
    wofuer: str
    bausteine: tuple[Baustein, ...]


def _p(kennung: str, titel: str, wofuer: str, *zeilen: tuple) -> Paket:
    return Paket(kennung, titel, wofuer, tuple(Baustein(*z) for z in zeilen))


_L, _W, _Z, _O, _A = "licht", "wetter", "zeit", "objektiv", "bildart"

PAKETE: tuple[Paket, ...] = (
    _p("tageslicht", "☀ Tageslicht", "natürliches Licht draußen und am Fenster",
       ("Fensterlicht", "Soft window light falls from the left and wraps gently around the subject.", _L, "tag"),
       ("Goldene Stunde", "Low golden hour sunlight rakes across the scene and casts long warm shadows.", _L, "tag"),
       ("Blaue Stunde", "The last blue hour light fills the scene while the first lamps begin to glow.", _L),
       ("Morgensonne", "Fresh morning sun streams in at a low angle and touches the edges with pale gold.", _L, "tag"),
       ("Mittagssonne", "Hard midday sun creates crisp shadows and bright, clean highlights.", _L, "tag"),
       ("Bedeckter Himmel", "An overcast sky gives even, shadowless light with gentle tones.", _L, "tag"),
       ("Licht durch Blätter", "Dappled sunlight filters through leaves and scatters bright spots across the scene.", _L, "tag"),
       ("Jalousie-Streifen", "Sunlight through window blinds draws parallel stripes of light and shadow.", _L, "tag"),
       ("Vorhanglicht", "Daylight glows through sheer white curtains and turns the room soft and airy.", _L, "tag"),
       ("Gegenlicht der Sonne", "The sun stands behind the subject and outlines the hair with a radiant rim of light.", _L, "tag"),
       ("Offener Schatten", "The subject stands in open shade, lit softly by the bright sky in front.", _L, "tag"),
       ("Sonne nach Regen", "Sunlight breaks through after the rain and sparkles on every wet surface.", _L, "tag"),
       ("Wasserreflexe", "Rippling light reflected from water dances across the surfaces.", "", "tag"),
       ("Wintersonne", "Pale winter sun hangs low and gives clear, cool light with long shadows.", _L, "tag"),
       ("Dachfenster", "A single skylight sends a bright shaft of daylight down into the room.", _L, "tag")),
    _p("studiolicht", "💡 Studiolicht", "Porträts, Mode und Produkte mit gesetztem Licht",
       ("Große Softbox", "A large softbox close to the camera gives smooth, flattering light with soft transitions.", _L),
       ("Rembrandt-Licht", "Rembrandt lighting leaves a small triangle of light on the shaded cheek.", _L),
       ("Schmetterlingslicht", "Butterfly lighting from high in front sculpts the cheekbones with a small shadow under the nose.", _L),
       ("Seitenlicht", "Strong side light models the form, one half bright and the other falling into shadow.", _L),
       ("Kantenlicht", "A narrow rim light from behind separates the silhouette from the dark background.",),
       ("Haarlicht", "A focused hair light from above adds a glossy sheen to the hair.",),
       ("Beauty Dish", "A beauty dish gives crisp but gentle light with a bright round reflection in the eyes.", _L),
       ("Ringlicht", "A ring light surrounds the lens and leaves a bright circle in the eyes.", _L),
       ("Low-Key", "Low-key lighting keeps most of the frame in deep shadow with only the essential contours lit.", _L),
       ("High-Key", "High-key lighting fills the frame with bright, airy tones on a white background.", _L),
       ("Zwei Farbfolien", "Two colored gels light the subject, teal from the left and magenta from the right.", _L),
       ("Harter Spot", "A single hard spotlight cuts a bright circle out of the darkness.", _L),
       ("Streiflicht", "Light grazes the surface from the side and brings out every bit of texture.",),
       ("Direkter Blitz", "Direct on-camera flash gives a bold editorial look with a sharp shadow on the wall.", _L),
       ("Lichtreflex im Auge", "A clear catchlight sparkles in both eyes.",)),
    _p("nachtlicht", "🌙 Nacht und Lampen", "Abend, Nacht, Kerzen und künstliches Licht",
       ("Kerzenlicht", "Warm candlelight flickers across the scene and fades softly into darkness.", _L, "nacht"),
       ("Neonlicht", "Plain glowing tubes of pink and blue neon bathe the scene in saturated colored light.", _L, "nacht"),
       ("Mondlicht", "Cool silver moonlight outlines the shapes and leaves deep blue shadows.", _L, "nacht"),
       ("Straßenlaterne", "A single street lamp casts a warm amber pool of light on the ground.", _L, "nacht"),
       ("Lagerfeuer", "Campfire light glows orange from below while sparks rise into the night.", _L, "nacht"),
       ("Lichterkette", "Strings of small warm bulbs glow in the background as soft round bokeh.", "", "nacht"),
       ("Nachttischlampe", "A small bedside lamp gives cozy warm light and leaves the corners of the room dim.", _L, "nacht"),
       ("Laternen", "Paper lanterns glow in warm red and orange above the scene.", _L, "nacht"),
       ("Bildschirmlicht", "The cool glow of a screen lights the face from the front in a dark room.", _L, "nacht"),
       ("Bühnenlicht", "Colored stage beams cut through haze from above.", _L, "nacht"),
       ("Autoscheinwerfer", "Car headlights shine from behind and stretch long shadows toward the camera.", _L, "nacht"),
       ("Kaminfeuer", "Firelight from a fireplace wavers over the scene in deep orange tones.", _L, "nacht"),
       ("Schaufenster", "Light from a shop window spills onto the dark street and lights the subject from the side.", _L, "nacht"),
       ("Stadtlichter", "Distant city lights blur into glowing dots behind the subject.", "", "nacht"),
       ("Leuchtende Pflanzen", "Bioluminescent plants give off a gentle cyan glow in the dark.", _L, "nacht"),
       ("Schwarzlicht", "Ultraviolet light makes painted patterns glow in vivid fluorescent colors.", _L, "nacht")),
    _p("atmosphaere", "🌫 Atmosphäre", "Luft, Dunst und kleine Teilchen, die Tiefe geben",
       ("Lichtstrahlen", "Visible shafts of light reach through hazy air.",),
       ("Staub im Licht", "Fine dust particles drift and shimmer in the beam of light.",),
       ("Leichter Dunst", "A thin haze softens the distance and separates foreground from background.",),
       ("Rauch", "Thin curls of smoke rise slowly and catch the light.",),
       ("Dampf", "Warm steam rises gently and blurs the edges behind it.",),
       ("Funken", "Tiny glowing embers float through the air.",),
       ("Blütenblätter", "Loose petals drift through the air around the subject.",),
       ("Herbstlaub fällt", "Golden autumn leaves tumble slowly through the frame.",),
       ("Glühwürmchen", "Fireflies glow as tiny points of warm light in the dusk.", "", "nacht"),
       ("Seifenblasen", "Soap bubbles float past with rainbow reflections on their surface.",),
       ("Pollen im Gegenlicht", "Backlit pollen hangs in the warm air like golden dust.", "", "tag"),
       ("Beschlagenes Glas", "Condensation on the glass blurs the view and small drops run down.",),
       ("Wind", "A light breeze moves the hair and fabric.",),
       ("Stille", "The scene feels quiet and still, as if time had paused.", "stimmung"),
       ("Konfetti", "Metallic confetti falls and flashes as it catches the light.",)),
    _p("wetter", "🌧 Wetter", "Regen, Nebel, Schnee und Himmel",
       ("Nieselregen", "Fine drizzle hangs in the air and leaves small beads of water on every surface.", _W),
       ("Starkregen", "Heavy rain falls in bright streaks and splashes on the ground.", _W),
       ("Nasser Asphalt", "The wet pavement mirrors the lights and colors above it.",),
       ("Morgennebel", "A soft, even veil of morning fog fills the distance and fades the background into pale layers.", _W, "tag"),
       ("Dichter Nebel", "Thick fog reduces the background to pale silhouettes.", _W),
       ("Sanfter Schneefall", "Large snowflakes fall slowly and settle on hair and shoulders.", _W),
       ("Schneesturm", "Wind-driven snow sweeps across the frame in white streaks.", _W),
       ("Frost", "Delicate frost crystals cover the surfaces and glitter in the light.",),
       ("Gewitterhimmel", "Dark storm clouds tower above and a distant flash of lightning brightens the horizon.", _W),
       ("Wolkenspiel", "Broken clouds let patches of sunlight wander over the landscape.", _W, "tag"),
       ("Regenbogen", "A faint rainbow arches across the clearing sky.", "", "tag"),
       ("Sternenhimmel", "A clear night sky full of stars stretches above the scene.", _W, "nacht"),
       ("Polarlicht", "Green and violet aurora ribbons sweep across the night sky.", _W, "nacht"),
       ("Sommerhitze", "Shimmering heat haze ripples above the hot ground.", _W, "tag"),
       ("Regen am Fenster", "Raindrops run down the window and blur the lights outside.",)),
    _p("farben", "🎨 Farbstimmung", "Farbwelt und Kontrast des ganzen Bildes",
       ("Warm und golden", "The palette is warm, with honey, amber and soft gold tones.", "farbe"),
       ("Kühl und blau", "The palette is cool, with steel blue, slate and pale cyan tones.", "farbe"),
       ("Türkis und Orange", "A teal and orange color contrast separates the warm skin from the cool background.", "farbe"),
       ("Pastell", "Soft pastel tones of blush, mint and lavender fill the image.", "farbe"),
       ("Erdtöne", "Earthy tones of terracotta, ochre, olive and sand run through the image.", "farbe"),
       ("Juwelentöne", "Rich jewel tones of emerald, sapphire and ruby stand out against dark surroundings.", "farbe"),
       ("Schwarzweiß", "A black and white image with deep blacks, silver midtones and bright highlights.", "farbe"),
       ("Sepia", "Warm sepia tones give the image the feeling of an old print.", "farbe"),
       ("Eine Akzentfarbe", "The scene is muted and neutral, with one vivid red accent drawing the eye.", "farbe"),
       ("Ton in Ton", "The whole image stays within one color family in many different shades.", "farbe"),
       ("Kräftig und bunt", "Bold saturated colors meet in playful, high-contrast combinations.", "farbe"),
       ("Gedämpft", "Muted, slightly desaturated colors keep the mood calm and understated.", "farbe"),
       ("Rosé und Kupfer", "Rose gold and copper tones glow softly throughout the image.", "farbe"),
       ("Violett und Cyan", "Violet shadows and cyan highlights give the image a futuristic tint.", "farbe"),
       ("Waldgrün", "Deep forest greens and mossy tones surround the subject.", "farbe"),
       ("Creme und Weiß", "Cream, ivory and warm white tones create a light and tender look.", "farbe"),
       ("Tiefe Schatten", "Deep, rich shadows contrast with a few carefully placed highlights.", "kontrast"),
       ("Sanfter Kontrast", "Gentle contrast and lifted shadows keep the image soft.", "kontrast")),
    _p("stimmung", "💗 Gefühl", "welches Gefühl das Bild ausstrahlt",
       ("Gemütlich", "The mood is cozy and intimate, like a quiet evening at home.", "stimmung"),
       ("Romantisch", "The mood is romantic and tender.", "stimmung"),
       ("Verträumt", "The mood is dreamy, with a soft glow around the bright areas.", "stimmung"),
       ("Geheimnisvoll", "The mood is mysterious, with half of the scene hidden in shadow.", "stimmung"),
       ("Melancholisch", "The mood is melancholic and thoughtful.", "stimmung"),
       ("Fröhlich", "The mood is joyful and light-hearted.", "stimmung"),
       ("Episch", "The mood is epic and grand, with the surroundings towering over the subject.", "stimmung"),
       ("Friedlich", "The mood is peaceful and calm.", "stimmung"),
       ("Spannend", "The mood is tense, as if something were about to happen.", "stimmung"),
       ("Sinnlich", "The mood is sensual and elegant.", "stimmung"),
       ("Nostalgisch", "The mood is nostalgic, like a treasured memory.", "stimmung"),
       ("Kraftvoll", "The mood is powerful and confident.", "stimmung"),
       ("Magisch", "The mood is magical, with a subtle shimmer in the air.", "stimmung"),
       ("Festlich", "The mood is festive, warm and sparkling.", "stimmung"),
       ("Frech", "The mood is playful and cheeky.", "stimmung")),
    _p("kamera", "📷 Kamera und Objektiv", "Brennweite, Schärfe und Aufnahmeart",
       ("Porträt 85 mm", "Shot on an 85mm portrait lens with natural proportions and a softly blurred background.", _O),
       ("Natürlich 50 mm", "Shot on a 50mm lens with a perspective close to human vision.", _O),
       ("Reportage 35 mm", "Shot on a 35mm lens that includes the surroundings and feels close to the action.", _O),
       ("Weitwinkel 24 mm", "Shot on a 24mm wide-angle lens with strong depth and sweeping surroundings.", _O),
       ("Tele 135 mm", "Shot on a 135mm lens that compresses the distance and melts the background.", _O),
       ("Makro", "A macro lens reveals the smallest surface details at very close range.", _O),
       ("Fischauge", "A fisheye lens bends the edges of the frame into a playful curve.", _O),
       ("Anamorph", "An anamorphic lens gives oval bokeh and long horizontal light flares.", _O),
       ("Offene Blende", "At f/1.4 only the eyes are in sharp focus and everything behind dissolves into blur.", "schaerfe"),
       ("Alles scharf", "At f/11 the scene stays in sharp focus from the foreground to the horizon.", "schaerfe"),
       ("Scharfe Augen", "Sharp focus rests on the eyes and face.",),
       ("Weiches Bokeh", "Background lights turn into large, creamy circles of bokeh.",),
       ("Unscharfer Vordergrund", "Blurred foreground elements frame the subject and add depth.",),
       ("Mitzieher", "A panning shot keeps the subject sharp while the background streaks with motion.", "bewegung"),
       ("Eingefrorene Bewegung", "A very fast shutter freezes every drop and strand of hair in mid-air.", "bewegung"),
       ("Langzeitbelichtung", "A long exposure turns moving lights and water into smooth flowing trails.", "bewegung"),
       ("Linsenreflexe", "Soft lens flares drift across the frame from the bright light source.",),
       ("Weichzeichner", "A diffusion filter gives the highlights a gentle glow.",)),
    _p("blickwinkel", "📐 Blickwinkel und Ausschnitt", "wo die Kamera steht und wie viel sie zeigt",
       ("Extreme Nahaufnahme", "An extreme close-up fills the frame with the eyes and lips.", "ausschnitt"),
       ("Nahaufnahme", "A close-up shows the face and shoulders.", "ausschnitt"),
       ("Halbnah", "A medium shot shows the subject from the waist up.", "ausschnitt"),
       ("Halbtotale", "A medium full shot shows the subject from the knees up.", "ausschnitt"),
       ("Ganzkörper", "A full body shot shows the subject from head to toe with room around the figure.", "ausschnitt"),
       ("Totale", "A wide establishing shot sets the small figure into a vast environment.", "ausschnitt"),
       ("Auf Augenhöhe", "The camera is lowered to the eye level of the subject, lens at the height of the face.", "hoehe"),
       ("Von unten", "A low camera position looks up at the subject and makes the figure appear tall and strong.", "hoehe"),
       ("Von oben", "The camera looks down at the subject from a high position.", "hoehe"),
       ("Vogelperspektive", "A top-down bird's-eye view shows the scene as a graphic arrangement.", "hoehe"),
       ("Bodennah", "The camera sits just above the ground with the foreground stretching away.", "hoehe"),
       ("Über die Schulter", "The view passes over a shoulder toward the center of attention.", "seite"),
       ("Profil", "The face is seen in clean side profile.", "seite"),
       ("Dreiviertel", "The subject is turned to a three-quarter view.", "seite"),
       ("Rückansicht", "The subject is seen from behind, facing into the scene.", "seite"),
       ("Schräge Kamera", "A tilted camera angle adds energy and tension.",)),
    _p("bildaufbau", "🖼 Bildaufbau", "Anordnung, Tiefe und Rahmen",
       ("Drittelregel", "The subject sits on the left third of the frame with open space to the right.", "platz"),
       ("Symmetrie", "The composition is perfectly symmetrical with the subject in the center.", "platz"),
       ("Viel freier Raum", "Generous empty space surrounds the small subject.", "platz"),
       ("Rahmen im Bild", "A doorway frames the subject like a picture within the picture.",),
       ("Führende Linien", "Strong lines in the surroundings lead the eye straight to the subject.",),
       ("Drei Ebenen", "Clear foreground, middle ground and background layers create depth.",),
       ("Spiegelung im Wasser", "Still water below mirrors the whole scene.",),
       ("Spiegel", "A mirror shows a second view of the subject.",),
       ("Durch Glas", "The scene is viewed through a window with faint reflections on the glass.",),
       ("Silhouette", "The subject appears as a dark silhouette against the bright background.",),
       ("Schattenspiel", "A large, clearly shaped shadow falls on the wall behind the subject.",),
       ("Muster", "Repeating shapes form a rhythmic pattern behind the subject.",),
       ("Goldene Spirale", "The elements curve inward like a spiral toward the face.",),
       ("Schlichter Hintergrund", "A plain, softly graded backdrop keeps all attention on the subject.",),
       ("Pflanzen im Vordergrund", "Leaves and flowers in the foreground form a natural frame.",)),
    _p("material", "🧵 Material und Oberfläche", "Stoffe, Metall, Glas und Wasser glaubhaft",
       ("Seide", "Silk fabric flows in smooth folds with soft, liquid highlights.",),
       ("Satin", "Satin gleams along the creases and follows the movement of the pose.",),
       ("Samt", "Velvet absorbs the light and shows darker and brighter strokes in its pile.",),
       ("Spitze", "Delicate lace shows its fine floral pattern against the skin.",),
       ("Leder", "Supple leather shows fine grain, gentle creases and a low sheen.",),
       ("Latex", "Glossy latex reflects the lights in long, sharp highlights.",),
       ("Jeans", "Worn denim shows visible weave, faded edges and sturdy stitching.",),
       ("Grobstrick", "Chunky knitted wool shows thick stitches and tiny loose fibers.",),
       ("Durchscheinender Stoff", "Sheer fabric lets the light pass through and shows the shapes behind it.",),
       ("Pailletten", "Sequins scatter small points of light in all directions.",),
       ("Poliertes Metall", "Polished metal mirrors the surroundings in curved reflections.",),
       ("Gebürstetes Metall", "Brushed metal shows fine parallel lines and a muted sheen.",),
       ("Rost und Patina", "Rust and patina cover the old metal in layers of orange and green.",),
       ("Glas", "Clear glass bends the light and throws bright caustic patterns.",),
       ("Marmor", "Polished marble shows fine grey veins and a cool reflection.",),
       ("Altes Holz", "Weathered wood shows deep grain, small cracks and a warm tone.",),
       ("Beton", "Raw concrete shows fine pores and soft stains.",),
       ("Nasse Oberfläche", "Water beads and runs over the surface, catching bright highlights.",),
       ("Kristall", "Faceted crystal splits the light into small rainbow flecks.",),
       ("Fell", "Soft fur shows individual strands that catch the light at the edges.",)),
    _p("haut_haar", "✨ Gesicht, Haut und Haar", "lebendige Augen, Haut, Haare und Make-up",
       ("Natürliche Haut", "The skin shows natural texture with fine pores and soft tonal changes.", "haut"),
       ("Makelloses Make-up", "Flawless even-toned skin with full-coverage foundation and a soft satin finish.", "haut"),
       ("Glänzende Haut", "Dewy skin glows with moist highlights on cheekbones and shoulders.", "haut"),
       ("Nasse Haut", "Small water droplets rest on the skin and sparkle in the light.",),
       ("Durchscheinendes Licht", "Warm light shines softly through the ears and fingertips.",),
       ("Leuchtende Augen", "The irises show translucent depth with fine fibers and a bright reflection.",),
       ("Lächelnde Augen", "A genuine smile reaches the eyes and lifts the cheeks.", "blick"),
       ("Verträumter Blick", "The gaze drifts past the camera, lost in thought.", "blick"),
       ("Direkter Blick", "The eyes look straight into the camera with calm confidence.", "blick"),
       ("Wehendes Haar", "Loose strands of hair float in the breeze and catch the light.", "haar"),
       ("Nasses Haar", "Wet hair clings in glossy strands to neck and shoulders.", "haar"),
       ("Glänzendes Haar", "The hair falls smoothly with a clear band of shine.", "haar"),
       ("Zerzaustes Haar", "Slightly tousled hair looks natural and relaxed.", "haar"),
       ("Rote Lippen", "Classic red lips with a velvety matte finish stand out.", "lippen"),
       ("Glänzende Lippen", "Glossy lips reflect a small bright highlight.", "lippen"),
       ("Rauchige Augen", "Smoky eye makeup blends from charcoal to warm bronze.",),
       ("Glitzer", "Fine glitter around the eyes sparkles with every reflection.",)),
    _p("pose", "🕺 Pose und Bewegung", "Haltung, Hände und Dynamik",
       ("Entspannt sitzend", "The subject sits relaxed with hands resting loosely on the lap.", "pose"),
       ("Angelehnt", "The subject leans casually against the wall with one knee slightly bent.", "pose"),
       ("Kontrapost", "The weight rests on one leg, so hips and shoulders tilt in opposite directions.", "pose"),
       ("Im Gehen", "The subject walks toward the camera in mid-stride with fabric in motion.", "pose"),
       ("Tanz", "The subject is caught in a flowing dance movement with arms extended.", "pose"),
       ("Sprung", "The subject is caught at the highest point of a jump.", "pose"),
       ("Drehung", "The subject spins, and hair and fabric fan out in a circle.", "pose"),
       ("Liegend", "The subject lies comfortably on one side with the head propped on one hand.", "pose"),
       ("Kniend", "The subject kneels upright, with the camera lowered to the height of the face.", "pose"),
       ("Gestreckt", "The subject stretches upward with both arms and a long, elegant body line.", "pose"),
       ("Blick zurück", "The subject walks away and glances back with a smile.", "pose"),
       ("Hand im Haar", "One hand runs slowly through the hair.", "haende"),
       ("Hand am Kinn", "The chin rests lightly on the back of one hand.", "haende"),
       ("Tasse in den Händen", "Both hands hold a warm cup close to the chest.", "haende"),
       ("Hände in den Taschen", "Both hands rest in the pockets in a relaxed way.", "haende")),
    _p("innenraum", "🏠 Orte drinnen", "Räume mit passenden Einzelheiten",
       ("Café", "The scene takes place in a small café with wooden tables, steaming cups and large windows.", "ort"),
       ("Bibliothek", "Tall shelves full of old books surround the scene, with brass reading lamps on the desks.", "ort"),
       ("Schlafzimmer", "The scene takes place in a calm bedroom with rumpled linen sheets and soft pillows.", "ort"),
       ("Loft", "The scene takes place in an industrial loft with brick walls and tall steel windows.", "ort"),
       ("Atelier", "The scene takes place in an artist's studio with canvases, brushes and paint-stained floors.", "ort"),
       ("Gewächshaus", "Lush plants fill a glass greenhouse with humid, bright air.", "ort"),
       ("Bar", "The scene takes place at a dark wooden bar with glowing bottles on backlit shelves.", "ort"),
       ("Küche", "The scene takes place in a rustic kitchen with copper pots and flour on the table.", "ort"),
       ("Badezimmer", "The scene takes place in a tiled bathroom with a freestanding tub and steam in the air.", "ort"),
       ("Theater", "Red velvet curtains and golden ornaments fill an old theater.", "ort"),
       ("Zugabteil", "The scene takes place in a train compartment while the landscape rushes past the window.", "ort"),
       ("Fotostudio", "The scene takes place in a photo studio with a seamless paper backdrop.", "ort"),
       ("Plattenladen", "The scene takes place in a record store with crates of vinyl and posters on the walls.", "ort"),
       ("Museum", "The scene takes place in a quiet museum hall with high ceilings and marble floors.", "ort"),
       ("Dachboden", "The scene takes place in an old attic with wooden beams and a round window.", "ort")),
    _p("draussen", "🏞 Orte draußen", "Natur und Stadt als Kulisse",
       ("Strand", "The scene takes place on a wide beach with wet sand and gentle waves.", "ort"),
       ("Wald", "Tall trees, ferns and mossy ground surround the scene.", "ort"),
       ("Berge", "Snow-capped mountains rise behind a clear alpine lake.", "ort"),
       ("Blumenwiese", "The scene takes place in a meadow full of wildflowers and tall grass.", "ort"),
       ("Lavendelfeld", "Rows of blooming lavender run toward the horizon.", "ort"),
       ("Großstadt", "The scene takes place on a busy city street with glass towers and moving traffic.", "ort"),
       ("Altstadtgasse", "The scene takes place in a narrow cobblestone alley with old facades and flower boxes.", "ort"),
       ("Dachterrasse", "The scene takes place on a rooftop terrace high above the city skyline.", "ort"),
       ("Wüste", "Smooth sand dunes stretch out in sharp curves of light and shadow.", "ort"),
       ("Hafen", "The scene takes place at a small harbor with wooden boats and coiled ropes.", "ort"),
       ("Kirschblüten", "Blooming cherry trees form a pink canopy over the path.", "ort"),
       ("Wasserfall", "A tall waterfall plunges into a pool and fills the air with fine mist.", "ort"),
       ("Bambuswald", "Tall green bamboo stalks rise in dense rows on both sides.", "ort"),
       ("Tankstelle", "The scene takes place at a lonely roadside gas station under fluorescent lights.", "ort"),
       ("Jahrmarkt", "The scene takes place at a fairground with a Ferris wheel and colorful bulbs.", "ort"),
       ("Verlassene Fabrik", "Broken windows and climbing plants fill an abandoned factory hall.", "ort"),
       ("Garten", "The scene takes place in an overgrown garden with roses and an old stone bench.", "ort")),
    _p("jahreszeit", "🍂 Jahres- und Tageszeit", "wann das Bild spielt",
       ("Frühling", "It is early spring with fresh green leaves and the first blossoms.", "jahreszeit"),
       ("Sommer", "It is high summer with lush greenery and warm air.", "jahreszeit"),
       ("Herbst", "It is autumn with red and golden foliage.", "jahreszeit"),
       ("Winter", "It is winter with snow-covered ground and visible breath in the cold air.", "jahreszeit"),
       ("Sonnenaufgang", "The sun is just rising and the sky glows in peach and pale blue.", _Z, "tag"),
       ("Vormittag", "It is a bright, clear morning.", _Z, "tag"),
       ("Nachmittag", "It is a lazy, sunny afternoon.", _Z, "tag"),
       ("Sonnenuntergang", "The sun is setting and the sky burns in orange, pink and violet.", _Z, "tag"),
       ("Abenddämmerung", "Dusk settles in and the sky fades from violet to deep blue.", _Z),
       ("Mitternacht", "It is the middle of the night and the streets are quiet.", _Z, "nacht")),
    _p("foto_stil", "🎞 Foto- und Filmstil", "wie ein bestimmtes Foto oder ein Kinofilm",
       ("Kinofilm", "A cinematic film still with careful framing and rich, controlled colors.", _A),
       ("Analoger Film", "An analog film photograph with fine grain and gentle color shifts.", _A),
       ("Sofortbild", "An instant photo with soft contrast, faded colors and a white border.", _A),
       ("Modefoto", "A high-fashion editorial photograph with a strong pose and clean styling.", _A),
       ("Schnappschuss", "A candid snapshot caught in an unposed, natural moment.", _A),
       ("Straßenfoto", "A street photograph full of everyday life and layered depth.", _A),
       ("Film Noir", "A film noir scene with hard contrast, long shadows and drifting smoke.", _A),
       ("Science-Fiction-Film", "A science fiction film still with glowing panels and sleek surfaces.", _A),
       ("Fantasyfilm", "A fantasy film still with ornate costumes and an enchanted landscape.", _A),
       ("80er-Jahre", "A 1980s style photograph with neon accents, big hair and soft focus.", _A),
       ("90er-Jahre", "A 1990s style photograph with direct flash, grain and casual clothes.", _A),
       ("Naturdokumentation", "A wildlife documentary photograph taken from a respectful distance.", _A),
       ("Produktfoto", "A clean product photograph with precise reflections on a smooth surface.", _A),
       ("Food-Foto", "An appetizing food photograph with fresh ingredients and rising steam.", _A),
       ("Architekturfoto", "An architectural photograph with straight vertical lines and clear geometry.", _A),
       ("Boudoir", "A tasteful boudoir photograph with soft fabrics and gentle light.", _A)),
    _p("kunst_stil", "🖌 Gemalt und gezeichnet", "Bilder, die nicht wie ein Foto aussehen sollen",
       ("Aquarell", "A watercolor painting with transparent washes, soft edges and visible paper texture.", _A),
       ("Ölgemälde", "An oil painting with visible brushstrokes and thick, layered paint.", _A),
       ("Anime", "An anime illustration with clean line art, large expressive eyes and cel shading.", _A),
       ("Comic", "A comic book illustration with bold ink outlines and halftone dots.", _A),
       ("Bleistift", "A pencil drawing with fine hatching and smudged graphite shadows.", _A),
       ("Kohle", "A charcoal drawing with deep blacks and rough, expressive strokes.", _A),
       ("Tuschezeichnung", "An ink wash painting with flowing brush lines and wide empty areas.", _A),
       ("Jugendstil", "An Art Nouveau illustration with flowing ornamental lines and floral borders.", _A),
       ("Art déco", "An Art Deco poster with geometric shapes and gold accents.", _A),
       ("Bilderbuch", "A storybook illustration with warm colors and charming small details.", _A),
       ("3D-Animation", "A 3D animated film render with soft shapes and expressive features.", _A),
       ("Knetfigur", "A clay animation scene with handmade figures and visible fingerprints.", _A),
       ("Papierkunst", "A layered paper cut artwork with small shadows between the sheets.", _A),
       ("Pixelkunst", "A pixel art scene with a limited color palette and crisp square pixels.", _A),
       ("Konzeptzeichnung", "A concept art painting with loose brushwork and strong atmosphere.", _A),
       ("Buntglas", "A stained glass artwork with dark lead lines and glowing colored panes.", _A)),
    _p("fantasie", "🔮 Fantasie und Zukunft", "Magie, Cyberpunk und Traumwelten",
       ("Cyberpunk-Stadt", "Towering cyberpunk buildings with holographic signs rise into the rain.", "ort", "nacht"),
       ("Raumschiff", "The scene takes place inside a spaceship with curved panels and a view of the stars.", "ort"),
       ("Zauberwald", "Ancient trees with glowing mushrooms fill an enchanted forest.", "ort"),
       ("Schwebende Inseln", "Floating islands with waterfalls drift among the clouds.", "ort"),
       ("Unterwasserwelt", "The scene takes place underwater, with coral, drifting hair and rays from the surface.", "ort"),
       ("Schloss", "The scene takes place in a grand castle hall with banners and tall arched windows.", "ort"),
       ("Magische Energie", "Glowing ribbons of energy swirl around the hands.",),
       ("Hologramme", "Translucent holographic displays float in front of the subject.",),
       ("Leuchtende Runen", "Ancient runes glow softly on stone and skin.",),
       ("Flügel", "Large feathered wings spread out behind the subject.",),
       ("Kristallhöhle", "Huge glowing crystals fill a dark cave with violet and blue light.", "ort"),
       ("Steampunk", "Brass gears, leather straps and small steam vents decorate the scene.",),
       ("Riesiger Mond", "An enormous full moon fills the sky behind the subject.", "", "nacht"),
       ("Spiegelwelt", "The ground is a perfect mirror that doubles the sky.",),
       ("Schwerelos", "Hair, fabric and small objects float weightlessly in the air.",)),
)

NACH_ID = {p.id: p for p in PAKETE}
ANZAHL = sum(len(p.bausteine) for p in PAKETE)
MAX_JE_ABRUF = 6
_NACH_NAME = {b.name.casefold(): b for p in PAKETE for b in p.bausteine}


def uebersicht() -> str:
    """Kennungen der Pakete mit Zweck – für die Anleitung der KI."""
    return " · ".join(f"{p.id} ({p.wofuer})" for p in PAKETE)


def _passt(p: Paket, wort: str) -> bool:
    w = wort.casefold()
    return w == p.id or w in p.titel.casefold() or w in p.wofuer.casefold()


def finden(wunsch: str) -> list[Paket]:
    """Pakete zu Kennungen oder Stichworten (durch Komma oder Leerzeichen getrennt); auch über Bausteinnamen."""
    raus: list[Paket] = []
    for wort in [w for w in re.split(r"[,;\s]+", wunsch or "") if len(w) > 2]:
        treffer = [NACH_ID[wort.casefold()]] if wort.casefold() in NACH_ID else [
            p for p in PAKETE if _passt(p, wort) or any(wort.casefold() in b.name.casefold() for b in p.bausteine)]
        raus += [p for p in treffer if p not in raus]
    return raus[:MAX_JE_ABRUF]


def fuer_ki(wunsch: str) -> str:
    """Die passenden Pakete als Text – ohne Wunsch oder Treffer die Übersicht."""
    pakete = finden(wunsch)
    if not pakete:
        return ("Prompt-Pakete für Krea 2 – paket nennt eine oder mehrere Kennungen (Komma):\n"
                + "\n".join(f"- {p.id}: {p.wofuer} ({len(p.bausteine)} Bausteine)" for p in PAKETE))
    zeilen = ["Bausteine für deinen Prompt. Nimm wenige, die zusammenpassen (meist ein Licht, eine Stimmung, eine Kamera, "
              "höchstens fünf), und formuliere sie auf die Szene um statt sie zu kopieren. Eine Lichtquelle, eine Tageszeit, "
              "ein Bildstil. Was der Nutzer sich wünscht, geht vor."]
    for p in pakete:
        zeilen.append(f"\n{p.id} – {p.wofuer}:")
        zeilen += [f"- {b.name}: {b.satz}" for b in p.bausteine]
    return "\n".join(zeilen)


# --- Vorschlag zur Nachricht --------------------------------------------------------------------------------------

_MALEN = re.compile(
    r"(?i)\b(?:male|malst|malen|gemalt|zeichne\w*|(?:bild|foto)(?:er|chen|s|serie|shooting)?|selfies?|portr[äa]i?ts?|"
    r"wallpaper|(?:draw|paint)(?:ing)?|pictures?|photos?)\b|(?:^|[.!?,]\s*|\b(?:bitte|und|dann|komm)\s+)mal\s+"
    r"(?:mir|dich|uns|ein\w*|noch)\b")
_GEMALT = re.compile(r"(?i)\b(?:zeichn\w*|anime|manga|comic|aquarell|ölgemälde|gemälde|bleistift|skizze|cartoon)\b")

# Stichwort in der Nachricht → Bausteine, die dazu passen
_THEMEN: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"disco|disko|party|club|tanz|konzert|bühne|dance|musik|song|lied", ("Bühnenlicht", "Konfetti", "Zwei Farbfolien", "Lichterkette", "Tanz", "Violett und Cyan")),
    (r"regen|verregnet", ("Regen am Fenster", "Nasser Asphalt", "Nieselregen", "Nachttischlampe")),
    (r"gemütlich|kuschel|couch|sofa|decke|cozy", ("Gemütlich", "Nachttischlampe", "Warm und golden", "Grobstrick")),
    (r"romantisch|verliebt|liebe|valentin|kuss", ("Romantisch", "Kerzenlicht", "Rosé und Kupfer", "Weiches Bokeh")),
    (r"weihnacht|advent|silvester|neujahr", ("Festlich", "Lichterkette", "Kaminfeuer", "Sanfter Schneefall")),
    (r"schnee|winter|eis\b", ("Winter", "Sanfter Schneefall", "Frost", "Wintersonne")),
    (r"strand|meer|urlaub|bikini|pool|see\b", ("Strand", "Goldene Stunde", "Wasserreflexe", "Wehendes Haar")),
    (r"sommer|sonne\b|sonnig", ("Sommer", "Goldene Stunde", "Pollen im Gegenlicht", "Linsenreflexe")),
    (r"herbst|halloween", ("Herbst", "Herbstlaub fällt", "Erdtöne", "Morgennebel")),
    (r"frühling|blume|blüte|garten", ("Blumenwiese", "Blütenblätter", "Licht durch Blätter", "Pastell")),
    (r"wald|natur|wiese|berg", ("Wald", "Morgennebel", "Lichtstrahlen", "Waldgrün")),
    (r"nacht|abend|mond", ("Mondlicht", "Straßenlaterne", "Stadtlichter", "Tiefe Schatten")),
    (r"stadt|straße|city|street", ("Großstadt", "Reportage 35 mm", "Führende Linien", "Stadtlichter")),
    (r"cyber|zukunft|neon|roboter|gam(?:er|ing)", ("Neonlicht", "Violett und Cyan", "Hologramme", "Nasser Asphalt")),
    (r"fantasy|magi|zauber|elfe|fee\b|hexe|drache", ("Zauberwald", "Magische Energie", "Glühwürmchen", "Magisch")),
    (r"weltraum|raumschiff|weltall|space", ("Raumschiff", "Schwerelos", "Kühl und blau")),
    (r"café|cafe|kaffee|frühstück", ("Café", "Fensterlicht", "Dampf", "Tasse in den Händen")),
    (r"bett|schlafzimmer|aufwachen|guten morgen", ("Schlafzimmer", "Vorhanglicht", "Seide", "Zerzaustes Haar")),
    (r"sexy|sinnlich|verführ|heiß|dessous|erotisch", ("Sinnlich", "Seitenlicht", "Seide", "Weichzeichner")),
    (r"traurig|melanchol|einsam|emotional", ("Melancholisch", "Regen am Fenster", "Kühl und blau", "Verträumter Blick")),
    (r"elegant|edel|gala|kleid|mode\b|fashion", ("Satin", "Modefoto", "Große Softbox", "Juwelentöne")),
    (r"retro|80er|vintage|nostalg", ("80er-Jahre", "Nostalgisch", "Analoger Film")),
    (r"tier|katze|hund|fuchs|vogel", ("Fell", "Tele 135 mm", "Gegenlicht der Sonne", "Bodennah")),
    (r"frech|lustig|witzig|spaß", ("Frech", "Kräftig und bunt", "Seifenblasen")),
)
_THEMEN_RX = tuple((re.compile(rf"(?i)\b(?:{m})"), namen) for m, namen in _THEMEN)
_FUELLEN = (("tageslicht", "studiolicht", "nachtlicht"), ("atmosphaere",), ("farben",), ("kamera",))
VORSCHLAG_THEMA = 5
VORSCHLAG_MINDEST = 4


def geht_ums_malen(text: str) -> bool:
    return bool(_MALEN.search(text or ""))


def vorschlag(text: str, zufall: random.Random | None = None) -> list[Baustein]:
    """Zusammenpassende Bausteine zur Nachricht. Ohne Thema je einer aus Licht, Atmosphäre, Farbe und Kamera –
    wechselnd, damit nicht jedes Bild gleich aussieht."""
    z = zufall or random.Random()
    gemalt = bool(_GEMALT.search(text or ""))
    raus: list[Baustein] = []

    def dazu(b: Baustein) -> bool:
        if b in raus or any(_widerspruch(b, a) for a in raus) or (gemalt and b.gruppe in ("bildart", "objektiv")):
            return False
        raus.append(b)
        return True

    themen = [z.sample(namen, len(namen)) for rx, namen in _THEMEN_RX if rx.search(text or "")]
    for n in [n for reihe in zip_longest(*themen) for n in reihe if n]:      # reihum: jedes Thema kommt vor
        if len(raus) >= VORSCHLAG_THEMA:
            break
        dazu(_NACH_NAME[n.casefold()])
    for pakete in _FUELLEN:
        if len(raus) >= VORSCHLAG_MINDEST:
            break
        auswahl = [b for k in pakete for b in NACH_ID[k].bausteine]
        next((b for b in z.sample(auswahl, len(auswahl)) if dazu(b)), None)
    return raus


def runden_hinweis(text: str) -> str:
    """Anhang an die Nachricht, wenn es ums Malen mit Krea 2 geht – sonst leer."""
    if not geht_ums_malen(text):
        return ""
    try:
        import imagegen
        if imagegen.backend() != imagegen.KREA:
            return ""
    except Exception:
        return ""
    return ("\n\n[System] ✨ Falls du jetzt malst: Diese Bausteine könnten zum Bild passen. Bau zwei bis vier davon in "
            "deinen prompt ein, auf die Szene umformuliert, bei einer Serie je Bild andere. Was der Nutzer sich wünscht, "
            "geht vor; Unpassendes lässt du weg. Mehr gibt es mit prompt_pakete. Erwähne diesen Hinweis nicht.\n"
            + "\n".join(f"- {b.satz}" for b in vorschlag(text)))


# --- Bild-Werkstatt: Sätze im Prompt an- und ausschalten --------------------------------------------------------

def aktive(prompt: str) -> list[Baustein]:
    """Bausteine, deren Satz wörtlich im Prompt steht."""
    return [b for p in PAKETE for b in p.bausteine if b.satz in (prompt or "")]


def _widerspruch(a: Baustein, b: Baustein) -> bool:
    return bool((a.gruppe and a.gruppe == b.gruppe) or (a.zeit and b.zeit and a.zeit != b.zeit))


def _ohne(prompt: str, satz: str) -> str:
    vor, _, nach = prompt.partition(satz)
    if not vor.strip():
        return nach.lstrip()
    return vor.rstrip(" ") + (" " + nach.lstrip(" ") if nach.strip() else "")


def umschalten(prompt: str, name: str) -> tuple[str, list[str]]:
    """Satz des Bausteins einfügen oder wieder herausnehmen. Ein widersprechender Baustein weicht dem neuen.
    Gibt den neuen Prompt und die Namen der gewichenen Bausteine zurück; eigener Text bleibt unverändert."""
    prompt = prompt or ""
    b = _NACH_NAME.get((name or "").casefold())
    if b is None:
        return prompt, []
    if b.satz in prompt:
        return _ohne(prompt, b.satz), []
    weg = [a for a in aktive(prompt) if _widerspruch(a, b)]
    for a in weg:
        prompt = _ohne(prompt, a.satz)
    vorne = prompt.rstrip()
    if vorne and vorne[-1] not in ".!?…\"”":
        vorne = vorne.rstrip(",;:") + "."
    return (f"{vorne} {b.satz}" if vorne else b.satz), [a.name for a in weg]

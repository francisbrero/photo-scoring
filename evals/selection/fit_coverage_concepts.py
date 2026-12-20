"""Rebuild the fixed PE-Core language directions from local model weights."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.special import logsumexp, softmax

from photo_score.triage import coverage

# timm/PE-Core-L-14-336 at 8eff41b3f687e50a323662c2dda5eb3588c6dd35.
_TEXT_SHA = "b1fff7093c32a01d98a2d82098f9adf788b30f0efee639916520b3e4302f786b"
_TOKENIZER_SHA = "43d4281659ce30b6aca2c7485944b3d73925bb7f87c7234daf3b6b094a6d618c"

_OBJECTS = {
    "wild landscape": (
        "an open landscape|a rolling valley|a steep mountain|a mountain range|"
        "a mountain summit|a volcanic crater|a snow covered mountain|a glacier|"
        "a misty hill|a canyon|a sheer cliff|a rocky outcrop|a boulder|a cave|"
        "a natural arch|a rock formation|a sand dune|a desert|a salt flat|"
        "a beautiful meadow|an open field|a marsh|a deep chasm|a wilderness trail|"
        "a dusty road|a field of ice|a forest path|a mountain pass|a distant ridge"
    ),
    "water": (
        "the open ocean|a swimming beach|a quiet beach|a rocky coast|"
        "a stretch of coastline|a tropical island|a lake|a winding river|"
        "a mountain stream|a pond|a tidal pool|a swimming pool|a canal|"
        "a huge waterfall|a bay|a view across water|sunlight sparkling on water|"
        "a crashing wave|a splash of water|a waterfall in the forest|"
        "still water with reflections|a distant ship at sea|a waterfront promenade|"
        "sea foam|a lagoon|a row of colorful umbrellas on the sand|a cliff above water"
    ),
    "plants": (
        "a forest|a thick jungle|a clearing in the forest|a woodland trail|"
        "a single tree|a row of trees|a canopy of trees|a tree in bloom|"
        "a solitary leaf|a flower|a cluster of flowers|a flower garden|a palm tree|"
        "a cactus|a field of crops|a field of flowers|a vineyard|an orchard|a farm|"
        "an agricultural terrace|an old barn|a park|a botanical garden|fall foliage|"
        "a fern|a bamboo grove|mushrooms|moss in a forest|a tangle of roots|"
        "a tree trunk|a field of sunflowers"
    ),
    "sky": (
        "a sunrise|a sunset|an approaching storm|an open sky|dark storm clouds|"
        "a rainbow|a patch of blue sky|a starry sky|the moon|the sun|a lightning bolt|"
        "a sky filled with dramatic clouds|snow falling|a foggy morning|a light mist|"
        "a rainy day|a sunset over water|a city sunset|a clear blue sky|"
        "northern lights|a beam of sunlight|a sky lit by fireworks"
    ),
    "animals": (
        "an animal|a wild animal in its habitat|a herd of wild animals|"
        "a single large animal|birds flying|a flock of birds|a bird on a branch|"
        "a bird in the water|a bird of prey|a sea bird|a small bird|an exotic bird|"
        "a horse|a dog|a cat|a farm animal|a herd of cattle|a sheep|a goat|"
        "a small mammal|a monkey|a deer|a camel|a bear|a giraffe|an elephant|"
        "a wild cat|a zebra|a wild animal in a zoo|a fish|marine life|reptiles|"
        "a butterfly|an insect|a lizard|a sea turtle|a whale|a dolphin|"
        "an underwater scene|animals grazing"
    ),
    "city": (
        "a city skyline|a city at night|a city seen from above|an aerial view|"
        "a modern city center|a street scene|a city sidewalk|a crowded street|"
        "a quiet side street|an empty street|a narrow alley|a cobblestone street|"
        "a bustling intersection|a pedestrian crossing|a row of colorful houses|"
        "a canal lined with buildings|a town square|a park in a city|"
        "a historic district|a small village|a hillside village|a remote village|"
        "a neighborhood|a shopping district|a street market|an open air cafe|"
        "a busy port|a city river|a marina|a sea port|an industrial district|"
        "city lights in the distance|a waterfront skyline"
    ),
    "buildings": (
        "a historic landmark|a famous building|a historic building|a modern building|"
        "an office tower|a skyscraper|a glass building|a construction site|"
        "a clock tower|a tower|a lighthouse|a windmill|an apartment block|a hotel|"
        "a country house|a private home|a rustic hut|a house on the water|"
        "a cluster of buildings|a factory|a warehouse|a farm building|a town hall|"
        "a university|a school|a theater|a stadium|a library|a museum|a castle|"
        "a palace|a fortress|ancient ruins|a monastery|a place of worship|a cathedral|"
        "a church|a mosque|a shrine|a temple|a pagoda|a monument|a war memorial|"
        "a cemetery|a public garden|a fountain"
    ),
    "architecture": (
        "a grand entrance|a gate|a stone archway|a tunnel|a bridge|"
        "a suspension bridge|an ornate facade|a doorway|a window|a balcony|"
        "a curved staircase|a flight of stairs|a wall|a row of columns|a dome|"
        "a vaulted ceiling|a tiled roof|a view across rooftops|a bell tower|"
        "a skylight|a stained glass window|an ornate interior|a glass ceiling|"
        "a roof structure|an interior courtyard|a corridor|a dark passage|a plaza|"
        "a fence|a handrail|an escalator|a terrace|a colonnade|a wooden pier|"
        "a walkway|an ornate architectural detail|a painted door|an entrance hall"
    ),
    "indoor": (
        "a room|a domestic interior|a hotel room|a bedroom|a living room|a kitchen|"
        "a chair|an empty table|a dining table|a restaurant interior|a cafe|a bar|"
        "a counter|an office|a classroom|a large lobby|a museum gallery|"
        "an exhibition hall|a souvenir shop|a shop interior|a supermarket|a workshop|"
        "a library of books|a deserted room|a crowd indoors|a theater stage|"
        "a train interior|the inside of an airplane|an indoor market|"
        "a religious ceremony|an altar|a lamp|a mirror|a set of shelves|"
        "a view through a window"
    ),
    "transport": (
        "a road|a long winding road|a highway|a line of cars|a road sign|traffic|"
        "a car|a vintage car|a sports car|a race car|a taxi|a van|a truck|"
        "a motorcycle|a scooter|a bicycle|a group of bicycles|a bus|a tram|a train|"
        "an old locomotive|a subway platform|a railway station|railway tracks|"
        "an airport|an airplane|an airplane wing|a helicopter|a cable car|"
        "a hot air balloon|a horse drawn carriage|a boat|a fishing boat|a canoe|"
        "a sailing boat|a group of boats|a ship|a cruise ship|a ferry|a speedboat|"
        "a rowboat|a boat dock|a bicycle path|a driver on the road|a person on a boat"
    ),
    "people": (
        "a person|a portrait|a face|a woman|a man|a smiling person|a group portrait|"
        "a couple|a group of friends|a family together|a child playing|"
        "a parent and child|an older person|a person in traditional clothing|"
        "a person in uniform|a tourist|a group of tourists|a worker|a street vendor|"
        "a farmer|a fisherman|a craftsperson|a soldier|a monk|a person praying|"
        "a dancer|a performer|a musician|a photographer|an artist|a runner|an athlete|"
        "a pedestrian|a silhouette of a person|a crowd of spectators|"
        "a group of people|a face in the crowd|a person in the distance|"
        "a person from behind|a person posing|a selfie|two people together|"
        "a person at work|a person standing alone"
    ),
    "gestures": (
        "a person walking|two people talking|a person laughing|people running|"
        "a person jumping|people eating|someone drinking coffee|a person resting|"
        "a person sitting|a person reading|people waiting|someone shopping|"
        "a person looking out over a view|a person pointing|"
        "a person looking at the camera|a person looking away|"
        "a person holding something|people embracing|a couple kissing|"
        "a person reaching|people crossing the street|a person with an umbrella|"
        "a person carrying goods|a person climbing stairs|"
        "a person silhouetted against the sky|a person taking a picture|"
        "people playing|a person riding a bicycle|someone preparing food|"
        "a person in a window|a person and an animal|people going about daily life"
    ),
    "activities": (
        "a sports match|a ball game|players on a field|a foot race|a soccer player|"
        "a baseball game|a team sport|a basketball game|an outdoor competition|"
        "a cyclist|a rider on horseback|a skier|a person snowboarding|a surfer|"
        "a person swimming|a person on the beach|a person fishing|a person hiking|"
        "a person climbing|a person paddling|a boat race|a person camping|"
        "a diver underwater|a person skiing|a skateboarder|a motor race|"
        "a sports arena|a person sailing|a person dancing|a band playing|"
        "a street performance|a live concert|a singer on stage|a crowd watching a show"
    ),
    "culture": (
        "a traditional festival|a religious festival|a parade|a street fair|"
        "a carnival|a fairground|a roller coaster|a ferris wheel|an amusement park|"
        "a wedding celebration|a protest march|a public gathering|a colorful costume|"
        "a mask|a ceremony|a flag|a public artwork|a mural|a wall of graffiti|"
        "a painting|a statue|a sculpture|a carved figure|a religious statue|"
        "a piece of ancient art|a mosaic|a collection of artifacts|a display case|"
        "a pattern of tiles|a piece of architecture|a shop window|a market stall|"
        "a handmade craft|a street decorated with lights|colorful lanterns|"
        "a stone carving|an elaborate decoration|a religious icon"
    ),
    "food": (
        "a meal|street food|a plate of food|a bowl of soup|a dessert|a pastry|"
        "a sandwich|a piece of fruit|a display of vegetables|fish for sale|"
        "meat being cooked|a pile of spices|a cup of coffee|a cup of tea|"
        "a glass of wine|a glass of beer|a drink|a picnic|a dinner party|"
        "a table set for a meal|a cook at work|a kitchen stall|a bakery|a food market|"
        "a waiter serving food"
    ),
    "details": (
        "an everyday object|a small detail|a book|a map|a poster|a document|a ticket|"
        "a museum label|a screen|an information sign|a shop sign|a neon sign|"
        "an advertisement|a logo|a price tag|a handwritten note|text on a wall|"
        "a street name sign|a menu|a compass|a clock|a camera|a toy|"
        "a piece of clothing|a pair of shoes|a colorful textile|a bag|a tool|"
        "a piece of machinery|a wheel|a souvenir|a bottle|a musical instrument|"
        "a flower arrangement|a holiday decoration|a collection of objects|"
        "a still life|an abstract pattern|an arrangement of stones|a piece of fabric|"
        "the texture of a wall|a reflection in glass|a shadow on the ground|a puddle|"
        "a streetlight|an overhead wire|an empty bench"
    ),
}

_STYLES = {
    "distance": (
        "an extreme close up|a close up|a detail shot|a cropped view|a medium shot|"
        "a full body portrait|a small figure in a vast landscape|a long shot|"
        "a wide angle view|a very wide vista|a panorama|an abstract image|"
        "a shallow depth of field|a sharp foreground and blurred background|"
        "a telephoto view|an aerial photograph|a view from a balcony|"
        "a view looking up|a view looking down|a ground level view|a view from a car|"
        "a view from a boat|a photo taken through glass|a picture taken at eye level|"
        "a landscape orientation photograph|a vertical photograph"
    ),
    "composition": (
        "a tight composition|a centered subject|a face filling the frame|"
        "a tiny subject|a subject in the foreground|a subject framed by architecture|"
        "a frame within a frame|a natural frame|a clean composition|"
        "a minimalist composition|a simple silhouette|strong geometric lines|"
        "a picture with leading lines|a vanishing point|a diagonal composition|"
        "a well defined horizon|a symmetrical composition|a striking pattern|"
        "a layered composition|a reflection|a mirrored image|a photo with depth|"
        "a photo with a sense of scale|a study in negative space|a clear focal point|"
        "a picture with two subjects|a complex scene|a sense of movement|"
        "a dynamic composition|a carefully arranged composition|a bold graphic image"
    ),
    "light": (
        "a photo in direct sunlight|a view in bright midday light|"
        "a photo lit by soft light|a view backlit by the sun|"
        "a photo with golden light|a view at dawn|a mid day scene|an afternoon scene|"
        "a photo taken at twilight|a night photograph|a blue hour photograph|"
        "a sunlit scene|a softly lit scene|a dramatic shadow|shafts of light|"
        "a clear silhouette|a subject in shadow|a dark room|"
        "a scene illuminated by artificial light|neon lights|candlelight|a lens flare|"
        "a misty landscape|a photo taken with a flash|a long exposure|"
        "a moody photograph|a view on a gray day|a dark photo|a high contrast photo|"
        "a photo taken during a storm"
    ),
    "color": (
        "a black and white photo|a monochromatic photo|a sepia toned photo|"
        "a high contrast image|a low contrast image|a colorful picture|"
        "a muted color palette|a pastel color palette|a red image|a yellow image|"
        "a green image|a blue image|a purple image|an orange image|a brown image|"
        "a gray image|a striking color contrast|a splash of color|"
        "a photo with vivid colors|a photo with warm colors|a photo with cool colors|"
        "a bright image|a dark image"
    ),
    "story": (
        "an establishing shot|an iconic view of a place|a candid moment|"
        "a special moment|a picture that tells a story|a moving portrait|"
        "a mysterious picture|an intimate scene|a photo with a clear subject|"
        "a scene with emotional impact|a picture full of life|"
        "an interaction between people|a glimpse of everyday life|a humorous moment|"
        "an expression of emotion|a spontaneous gesture|"
        "a solitary figure in the landscape|a quiet moment|a powerful sense of place|"
        "a documentary photograph|a moment of tension|a street photograph|"
        "an action shot|a striking juxtaposition|an unusual sight|"
        "a unique perspective|a playful scene|a picture full of energy|"
        "a group in action|an evocative landscape|a sense of adventure|"
        "an iconic skyline|a rare sight|a decisive moment"
    ),
    "selection": (
        "a stunning photograph|a beautiful photograph|a memorable travel photo|"
        "a photograph worthy of a magazine cover|a professional travel photo|"
        "an award winning photograph|a travel magazine spread|"
        "a striking magazine photograph|a powerful image|a postcard view|"
        "a photograph by a photojournalist|a well timed photograph|"
        "a sharp well exposed image|a breathtaking view|"
        "a beautiful scene with dramatic light|a richly detailed photo|"
        "a compelling subject|a perfectly composed photograph|"
        "a photo worthy of an exhibition|a portfolio photograph|a highlight of a trip|"
        "a fine art print|the best photo from a vacation|a photo worth keeping"
    ),
    "document": (
        "a snapshot|a personal memory|an ordinary holiday photograph|"
        "a tourist photograph|a posed family photo|a keepsake|a phone photo|"
        "a photo taken for reference|a record of a journey|a random photo|"
        "an everyday snapshot|a useful record|a catalog photo|"
        "a flat view from the road|a mundane subject|a boring picture|a private joke|"
        "an unremarkable photo|a generic image|a photo of nothing in particular|"
        "a test shot|a second version of a picture|a photo to delete|"
        "a photo to discard|an empty scene|an uninteresting view|"
        "a photo taken in haste"
    ),
    "flaws": (
        "a blurred photo|a photo out of focus|a picture spoiled by motion blur|"
        "a grainy photograph|an overexposed photo|an underexposed photo|"
        "a photo with blown out highlights|a hazy scene|a washed out picture|"
        "a picture with distracting objects|a cluttered background|"
        "a distant small subject|an obscured subject|a cut off subject|"
        "a poorly cropped photograph|a distracting foreground|a blocked view|"
        "a crooked photo|a bad photograph|a poorly composed picture|a person blinking|"
        "an awkward pose|a subject lost in shadow|too much sky|an empty foreground|"
        "a picture without a focal point|a disappointing image|a busy confusing scene|"
        "a harsh shadow|a dull scene with flat light"
    ),
}


def prompts() -> list[str]:
    """Two prompts describe each topic, followed by two for each style."""
    result = []
    for group in _OBJECTS.values():
        for item in group.split("|"):
            result.extend(
                (f"a photo of {item}.", f"a travel photograph showing {item}.")
            )
    for group in _STYLES.values():
        for item in group.split("|"):
            result.extend((f"{item}.", f"this is {item}."))
    return result


def group_sizes() -> np.ndarray:
    return np.array([group.count("|") + 1 for group in (_OBJECTS | _STYLES).values()])


def directions(vectors: np.ndarray, scale: float) -> coverage.Weights:
    """Average two unit vectors per concept and normalize the result again."""
    count = group_sizes()
    if (
        vectors.shape != (2 * count.sum(), 1024)
        or not np.allclose(np.linalg.norm(vectors, axis=-1), 1.0, atol=1e-5)
        or not np.isfinite(scale)
        or scale <= 0
    ):
        raise ValueError("Invalid text encoder output.")
    pairs = vectors.reshape(-1, 2, 1024)
    concepts = coverage._unit(pairs.mean(axis=1))
    if not np.allclose(np.linalg.norm(concepts, axis=1), 1.0, atol=1e-5):
        raise ValueError("The paired prompts must define a direction.")
    return {"concepts": concepts, "counts": count, "temperature": np.array(scale)}


def read(path: Path = coverage.WEIGHTS) -> coverage.Weights:
    """Read only fixed text directions, even when using the packaged archive."""
    with np.load(path, allow_pickle=False) as data:
        weights = {k: data[k] for k in ("concepts", "counts", "temperature")}
    vectors, scale = weights["concepts"], weights["temperature"]
    if (
        vectors.shape != (791, 1024)
        or not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)
        or not np.array_equal(group_sizes(), weights["counts"])
        or scale.shape != ()
        or not np.isfinite(scale)
        or scale <= 0
    ):
        raise ValueError("Invalid frozen text directions.")
    return weights


def language(weights: coverage.Weights, pe: np.ndarray) -> list[np.ndarray]:
    """Match the intermediate rounding of the archived training similarities.

    The first three fields are identical in the app. For the last, training
    took log probabilities before the final softmax. That constant shift
    occasionally matters when rounding a similarity to half precision.
    """
    fields = coverage.language(weights, pe)
    logits = pe @ weights["concepts"].T * float(weights["temperature"])
    columns = []
    for indices in np.split(np.arange(566), weights["counts"][:15].cumsum()):
        mass = logsumexp(logits[:, indices], axis=1)
        columns.append(mass - np.log(len(indices)) - logits.mean(axis=1))
    categories = softmax(np.column_stack(columns), axis=1)
    values = softmax(0.82 * np.log(categories + 1e-16), axis=1)
    fields[-1] = coverage._unit(np.sqrt(values))
    return fields


def _check(file: Path, expected: str) -> None:
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected checkpoint digest for {file.name}.")


def encode(directory: Path) -> coverage.Weights:
    """Run only the text tower on CPU. No hub or download client is used."""
    model = directory / "open_clip_model.safetensors"
    tokenizer = directory / "tokenizer.json"
    _check(model, _TEXT_SHA)
    _check(tokenizer, _TOKENIZER_SHA)

    import torch
    from open_clip.transformer import TextTransformer
    from safetensors.torch import load_file
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(tokenizer))
    rows = [tok.encode(text).ids for text in prompts()]
    if any(len(r) > 32 or r[0] != 49406 or r[-1] != 49407 for r in rows):
        raise ValueError("Expected CLIP text tokens with a 32-token context.")

    with torch.inference_mode(), torch.device("cpu"):
        checkpoint = load_file(model)
        scale = float(torch.exp(checkpoint["logit_scale"]))
        with torch.device("meta"):
            tower = TextTransformer(
                width=1024, output_dim=1024, heads=16, layers=24, context_length=32
            )
        text = {
            k.removeprefix("text."): v
            for k, v in checkpoint.items()
            if k.startswith("text.")
        }
        tower.load_state_dict(text, strict=True, assign=True)
        tower.attn_mask = tower.build_causal_mask()
        tower.eval()
        ids = torch.tensor([r + [0] * (32 - len(r)) for r in rows])
        output = torch.empty((len(rows), 1024))
        # Equal-length groups reduce the number of padded tokens evaluated.
        for batch in ids.argmax(1).argsort().split(28):
            tokens = ids[batch]
            end = tokens.argmax(1)
            n = int(end.max()) + 1
            x = tower.token_embedding(tokens[:, :n]) + tower.positional_embedding[:n]
            x = tower.transformer(x, attn_mask=tower.attn_mask[:n, :n])
            x = tower.ln_final(x[torch.arange(len(x)), end]) @ tower.text_projection
            output[batch] = torch.nn.functional.normalize(x, dim=-1)
        return directions(output.numpy(), scale)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Local PE-Core OpenCLIP directory."
    )
    parser.add_argument("out", type=Path, help="New .npz file for the text directions.")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    import torch

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    weights = encode(args.directory)
    with args.out.open("xb") as file:
        np.savez(file, **weights)

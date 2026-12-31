#!/usr/bin/env python3
"""Makes the photo-like pictures for ../index.html: islands, scenery, friends, props and word pictures.

FLUX.2 klein (Apache-2.0) paints each picture from a short description. Islands, friends and props also start from a
small layout picture in tools/layouts, modelled by us, so every landmark stays where the map expects it.
BiRefNet (MIT) then cuts the subject out of its white background.

  pip install torch diffusers transformers accelerate timm einops kornia pillow
  python tools/make_photos.py            make what is missing, cut everything out, save it for the page
  python tools/make_photos.py w_cat      make these again (names below; w_ is a word picture)
  python tools/make_art.py --pack        then write all pictures into the page

About 20 seconds a picture on a 4-core CPU, 1 to 3 minutes for scenery. Needs 16 GB of memory.
Raw pictures wait in $PHOTO_RAW (default /tmp/gen), finished ones in $ART_OUT (default /tmp/pip-art).
Always look at new pictures before publishing them: extra legs and odd objects do happen. Change the seed to try again.
"""
import gc, json, os, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
RAW, OUT = pathlib.Path(os.environ.get("PHOTO_RAW", "/tmp/gen")), pathlib.Path(os.environ.get("ART_OUT", "/tmp/pip-art"))
SEED = {'isle_beach_tall': 6}      # name: seed, for pictures whose first try was not good

WORDS = {
 'ant':'one shiny black ant, side view, macro',
 'bear':'one brown bear cub sitting, looking at camera',
 'bed':'one cosy wooden bed with blue blanket and white pillow',
 'bee':'one fuzzy honey bee flying, side view, macro',
 'boat':'one small red and white wooden sailing boat with a white sail',
 'book':'one open picture book lying flat with bright white pages and a blue cover, small drawings of flowers on the pages',
 'box':'one closed brown cardboard box',
 'bus':'one yellow school bus, three quarter view',
 'butterfly':'one orange monarch butterfly with wings wide open, seen from above',
 'car':'one shiny red small car, three quarter view',
 'carrot':'one fresh orange carrot with green leaves',
 'cat':'one cute ginger cat sitting, looking at camera',
 'cherries':'two shiny red cherries joined by green stems',
 'chick':'one fluffy yellow baby chick standing',
 'corn':'one yellow corn cob with green husk',
 'cow':'one friendly black and white cow standing, side view, head turned to camera',
 'crab':'one bright red crab, front view, claws raised',
 'cup':'one white tea cup filled with tea on a saucer',
 'dog':'one happy golden puppy lying down with its front paws forward, looking at camera',
 'duck':'one white duck standing, side view',
 'egg':'one brown hen egg standing upright',
 'fish':'one bright orange and white goldfish, side view',
 'fox':'one red fox sitting, looking at camera',
 'frog':'one bright green tree frog sitting, front view, looking at camera',
 'goat':'one white goat with small horns standing, side view',
 'grapes':'one bunch of purple grapes with a green leaf',
 'hat':'one black top hat with a red ribbon',
 'horse':'head and neck of one friendly brown horse with a dark mane, looking at camera',
 'icecream':'one ice cream cone with a scoop of strawberry ice cream',
 'insect':'one chunky green caterpillar, side view, macro',
 'ladybird':'one red ladybird with black spots, seen from above, macro',
 'lemon':'one yellow lemon with a green leaf',
 'lion':'one friendly male lion with a big mane sitting, looking at camera',
 'moon':'one glowing yellow crescent moon',
 'mouse':'one small grey mouse with big ears sitting, looking at camera',
 'nap':'one little puppy sleeping curled up on a soft cushion, eyes closed',
 'nest':'one bird nest made of twigs with three blue eggs inside',
 'nip':'one red crab claw nipping, pinching the end of a yellow pencil',
 'octopus':'one orange octopus with curly arms, front view',
 'orange':'one whole orange fruit with a green leaf',
 'pain':'one brown teddy bear with a white bandage around its head and a plaster on its knee',
 'paint':'one wooden artist palette with blobs of colourful paint and one paint brush',
 'pan':'one black frying pan seen from above at an angle',
 'panda':'one panda cub sitting, looking at camera',
 'pants':'one pair of blue children\'s trousers laid flat, seen from above',
 'pat':'one human hand gently patting a golden puppy on its head',
 'peach':'one ripe peach with a green leaf',
 'pear':'one green pear with a stem',
 'pig':'one cute pink piglet standing, looking at camera',
 'pin':'one red push pin, macro',
 'pineapple':'one whole pineapple with green crown',
 'pint':'one tall pint glass full of milk',
 'pit':'one round deep hole dug in brown earth with a small heap of soil beside it, seen from above at an angle',
 'plane':'one white and blue passenger aeroplane flying, three quarter view',
 'rabbit':'one fluffy white and brown rabbit sitting, looking at camera',
 'robot':'one cute small round toy robot with a big smiling friendly face, silver and light blue, standing, front view',
 'saint':'one small carved statue of a kind smiling saint in a long robe with a golden halo behind the head',
 'sap':'golden sticky tree sap dripping down a piece of brown tree trunk',
 'sat':'one brown teddy bear sat on a small wooden chair, front view',
 'satin':'one big bow made of shiny red satin ribbon',
 'sip':'one glass of orange juice with a red and white striped straw',
 'snail':'one garden snail with a brown spiral shell, side view',
 'snake':'one bright green snake coiled, head raised, friendly',
 'snap':'one black camera, front view',
 'spin':'one colourful striped wooden spinning top toy',
 'sun':'one bright glowing golden sun with soft rays, round',
 'sunflower':'one big sunflower with a green stem and leaves',
 'tan':'one red and white striped beach umbrella over a blue sun lounger',
 'tap':'one shiny silver water tap with a drop of water falling',
 'tiger':'one tiger cub sitting, looking at camera',
 'tin':'one closed shiny silver tin can with a plain red label without text',
 'tip':'one glass jar full of gold coins',
 'train':'one red and black steam train engine, three quarter view',
 'tree':'one round green oak tree with a brown trunk',
 'tulip':'one pink tulip flower with green leaves',
 'turtle':'one small green turtle walking, side view',
 'umbrella':'one open purple umbrella with a curved wooden handle',
 'watermelon':'one slice of red watermelon with black seeds and green rind',
 'zebra':'one zebra standing, side view, full body',
'apple':'one shiny red apple with a small green leaf, front view',
 'strawberry':'one ripe red strawberry with green leaves on top',
 'banana':'one ripe yellow banana, side view'}

ISLE = {'beach':('a real tropical island','real golden beach sand, real green grass, on the right side one big real apple tree full of red apples with a brown trunk, one real palm tree on the far left and one behind, a real green tree frog on the left sitting on two wooden toy blocks with the numbers 1 and 2, in the bottom left one small natural shallow pond with three colourful fish'),
'forest':('a real forest island','real sand shore, real lush green forest grass, real leafy trees, real pine trees, a real glazed purple clay pot with three big shiny soap bubbles with the letters s, a, t on them, three stacked painted wooden toy blocks, a real vintage steam train with one teal wagon with a white question mark, real stepping stones'),
'hills':('a real rocky mountain island','real reddish sand and rock, two real rocky mountains with snow on top, two real red toadstool mushrooms and one blue mushroom, a real fluffy orange and purple striped caterpillar with a green head, two big playing cards, one pink with a ring and one white with a gold star, real wild flowers, real stepping stones'),
'meadow':('a real flower meadow island','real sand shore, real bright green grass, real wild flowers, a real rainbow, three real shiny balloons red, blue and yellow tied to a wicker basket, a real white and red space rocket, a wooden seesaw with yellow balls on it, real stepping stones')}
SEA = {'beach':'#1fa3b0','forest':'#17808f','hills':'#2a7fa0','meadow':'#2c93bd'}
BG = {'beach':'a beautiful tropical beach, smooth empty golden sand filling the lower half, calm turquoise sea and blue sky with soft white clouds behind, tall palm trees at the left and right edges',
'forest':'a sunny forest clearing, smooth empty green grass filling the lower half, tall green trees and pines behind, soft sun rays, red toadstool mushrooms at the left and right edges',
'hills':'a mountain valley, smooth empty reddish path and short grass filling the lower half, snowy rocky mountains and soft blue sky behind, wild flowers at the left and right edges',
'meadow':'a sunny flower meadow, smooth empty bright green grass filling the lower half, soft rolling hills, a bright rainbow and blue sky with white clouds behind, colourful wild flowers at the left and right edges'}
PROPS = {'frog':(576,480,'one cute real green tree frog sitting, front view, big shiny eyes, wet skin'),
'loco':(544,416,'a real vintage steam locomotive toy made of painted red metal with brass details and black wheels, side view facing right'),
'caterpillar':(480,560,'the round face of a cute real fuzzy green caterpillar with big shiny brown eyes, a small smile and two feelers with orange tips'),
'rocket':(512,800,'a real space rocket with a smooth plain blank white metal body, a shiny orange nose cone and red metal fins, no windows, nothing on the body'),
'pod':(512,656,'one real big closed green seed pod with ribs and a curly stem'),
'tree':(544,640,'one real round leafy green tree with a brown trunk, no fruit'),
'plant_0':(480,528,'a real tiny green seedling with two leaves in a real terracotta flower pot'),'plant_1':(480,528,'a real young green plant with four leaves in a real terracotta flower pot'),'plant_2':(480,528,'a real pink daisy flower with green leaves in a real terracotta flower pot'),
'lily':(640,320,'one real flat green lily pad leaf with a notch, wet, glossy'),'lily_start':(640,320,'one real flat yellow brown lily pad leaf with a notch, wet, glossy')}
FRIENDS = ['round coral red furry creature with two pointed ears','tall blue furry creature with one big eye and a golden horn','mint green very fluffy woolly creature with a green leaf on its head','pink furry creature with a teal bow on its head','light brown furry creature with a small tuft of hair','purple furry square creature with three eyes and two feelers','white fluffy friendly little ghost creature','round yellow furry creature with soft orange spikes and two feelers','round bright raspberry red furry creature with two feelers','purple furry creature with round petals around it like a flower','orange furry square creature with two small white horns','tall green furry creature with three soft spikes on its head']

# where each landmark, its name and Pip stand on the square layout pictures, in percent
SPOTS = {"beach": [{"at": [29.3, 57.0], "label": [28.8, 68.8], "pip": [54.3, 76.9]}, {"at": [70.1, 48.8], "label": [73.0, 58.0], "pip": [51.1, 66.1]}, {"at": [34.0, 37.2], "label": [33.2, 18.8], "pip": [51.0, 53.4]}], "forest": [{"at": [29.3, 57.0], "label": [28.8, 68.8], "pip": [54.3, 76.9]}, {"at": [70.1, 48.8], "label": [73.0, 58.0], "pip": [51.1, 66.1]}, {"at": [34.0, 37.2], "label": [33.2, 17.9], "pip": [51.0, 53.4]}], "hills": [{"at": [29.3, 57.0], "label": [28.8, 68.8], "pip": [54.3, 76.9]}, {"at": [70.1, 48.8], "label": [73.0, 58.0], "pip": [51.1, 66.1]}, {"at": [34.0, 37.2], "label": [33.5, 26.4], "pip": [51.0, 53.4]}], "meadow": [{"at": [29.3, 57.0], "label": [28.8, 68.8], "pip": [54.3, 76.9]}, {"at": [70.1, 48.8], "label": [73.0, 58.0], "pip": [51.1, 66.1]}, {"at": [34.0, 37.2], "label": [33.4, 24.1], "pip": [51.0, 53.4]}]}
FRAME = {"wide": (1200, 800, 690, .53), "tall": (768, 1184, 620, .53)}   # width, height, size of the square layout, its centre


def no_ring(im):
    """The layouts have a white ring for foam. Left in, it turns into a stone wall."""
    px = im.load(); w, h = im.size
    for y in range(h):
        for x in range(w):
            if y > h * .45 and ((x / w - .495) / .455) ** 2 + ((y / h - .648) / .318) ** 2 > .74 and min(px[x, y][:3]) > 175: px[x, y] = (0, 0, 0, 0)
    return im


def jobs():
    from PIL import Image
    white = "Plain pure white background, very sharp detail, soft light"; J = []
    add = lambda name, w, h, prompt, seed=3, ref=None: J.append(dict(name=name, w=w, h=h, prompt=prompt, seed=SEED.get(name, seed), ref=ref))
    def layout(name): i = Image.open(HERE / "layouts" / f"{name}.webp").convert("RGBA"); b = Image.new("RGBA", i.size, "#ffffff"); b.alpha_composite(i); return b.convert("RGB")
    for k, v in WORDS.items(): add("w_" + k, 512, 512, f"Ultra realistic studio photograph of {v}. Only this subject, whole subject visible and centred, filling the frame, vivid natural colours, very sharp detail, soft light, plain pure white background, no text")
    for i, v in enumerate(FRIENDS): add(f"friend_{i}", 480, 528, f"Turn this into a hyper realistic photograph of a cute friendly {v}, soft real fur, big shiny realistic brown eyes, gentle smile, like a real animal in a film. Keep the same shape, pose and colours. Whole body, plain pure white background, very sharp detail, soft light", ref=layout(f"friend_{i}"))
    for k, (w, h, v) in PROPS.items(): add(k, w, h, f"Turn this into a hyper realistic studio photograph of {v}. Keep the same shape, position, size and angle. {white}", ref=layout(k))
    for k, (what, things) in ISLE.items():
        for side, (w, h, z, cy) in FRAME.items():
            b = Image.new("RGBA", (w, h), SEA[k]); b.alpha_composite(no_ring(Image.open(HERE / "layouts" / f"isle_{k}.webp").convert("RGBA")).resize((z, z), Image.LANCZOS), ((w - z) // 2, int(h * cy - z / 2)))
            add(f"isle_{k}_{side}", w, h, f"Turn this into a hyper realistic aerial drone photograph of {what} surrounded by clear turquoise ocean. Keep the same layout and every object in the same place and size: {things}. Gentle waves with soft foam wash onto its natural sandy edge. No other islands, no extra objects, no walls. Very sharp detail, natural sunlight, real shadows", 5, b.convert("RGB"))
            add(f"bg_{k}_{side}", w, h, f"Hyper realistic photograph of {BG[k]}. Eye level view, empty calm middle, no people, no animals, no text, bright cheerful daylight, very sharp detail", 7)
    add("room", 896, 768, "Hyper realistic photograph of a cosy sunny child's bedroom, eye level, empty round pink rug on a wooden floor in the middle, light blue wall, round window on the left, a framed gold star picture and a potted pink flower on the right, no people, no text", 7)
    add("night", 768, 1184, "Hyper realistic photograph of a clear night sky with small stars and soft purple clouds, a calm sea and an empty sandy beach at the very bottom lit by moonlight, no moon, no people, no text", 7)
    add("glow", 768, 768, "Hyper realistic photograph of soft warm golden bokeh lights, brighter in the centre, smooth, no objects, no text", 7)
    add("water", 512, 512, "Hyper realistic photograph of clear turquoise pond water seen from straight above, gentle ripples and sun glints, nothing else", 7)
    add("wood", 768, 512, "Hyper realistic photograph of a smooth light oak wooden table top seen from straight above, fine grain, nothing else", 7)
    add("bubble", 512, 512, "Hyper realistic photograph of one single big transparent soap bubble with thin rainbow reflections on its edge, centred, filling the frame, on a pure black background")
    add("flame", 320, 512, "Hyper realistic photograph of one bright orange and yellow rocket flame pointing straight down, wide at the top, on a pure black background")
    return J


def make(todo):
    import torch
    from diffusers import Flux2KleinPipeline
    name = os.environ.get("FLUX", "black-forest-labs/FLUX.2-klein-4B"); said = {}
    reader = Flux2KleinPipeline.from_pretrained(name, transformer=None, vae=None, torch_dtype=torch.bfloat16)
    with torch.no_grad():
        for j in todo: said[j["name"]] = reader.encode_prompt(j["prompt"], device="cpu", max_sequence_length=128)[0].clone()
    del reader; gc.collect(); painter = Flux2KleinPipeline.from_pretrained(name, text_encoder=None, tokenizer=None, torch_dtype=torch.bfloat16)
    for j in todo:
        ref = j["ref"] and j["ref"].resize((j["w"], j["h"]))
        painter(image=ref, prompt_embeds=said[j["name"]], height=j["h"], width=j["w"], guidance_scale=1.0, num_inference_steps=4, generator=torch.Generator().manual_seed(j["seed"])).images[0].save(RAW / f"{j['name']}.png"); print("made", j["name"], flush=True)


def cut_out(names):
    """Save each picture for the page: scenery as it is, flame and bubble by their brightness, the rest without background."""
    import numpy as np, torch
    from PIL import Image, ImageFilter
    from torchvision.transforms.functional import normalize, to_tensor
    from transformers import AutoModelForImageSegmentation
    net = AutoModelForImageSegmentation.from_pretrained(os.environ.get("BIREFNET", "ZhengPeng7/BiRefNet"), trust_remote_code=True).float().eval()
    for n in names:
        im = Image.open(RAW / f"{n}.png").convert("RGB"); whole = n.split("_")[0] in ("isle", "bg", "room", "night", "glow", "water", "wood")
        if n == "water": im = im.crop((112, 100, 432, 420))   # the calm middle
        if n == "flame": im = im.crop((60, 0, 260, 455)).transpose(Image.FLIP_TOP_BOTTOM)   # it was painted upwards, on a burner
        if whole: im.save(OUT / f"{n}.webp", quality=74 if n[:2] in ("is", "bg") else 70, method=6); continue
        if n in ("flame", "bubble"):
            a = np.asarray(im).astype("float32"); top = a.max(2, keepdims=True); rgba = np.concatenate([np.clip(a / np.maximum(top, 1) * 255, 0, 255), np.clip((top - 12) * 1.08, 0, 255)], 2).astype("uint8"); out = Image.fromarray(rgba)
            if n == "bubble": out = out.crop(out.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox())
        else:
            with torch.no_grad(): m = net(normalize(to_tensor(im.resize((768, 768))), [.485, .456, .406], [.229, .224, .225])[None])[-1].float().sigmoid()[0, 0]
            m = Image.fromarray((m.numpy() * 255).astype("uint8")).resize(im.size, Image.LANCZOS); a = np.asarray(im).astype("float32"); k = np.asarray(m).astype("float32")[..., None] / 255
            a = np.where(k > .02, np.clip((a - 255 * (1 - k)) / np.maximum(k, .02), 0, 255), a)   # take the white glow out of soft edges
            out = Image.fromarray(np.concatenate([a, k * 255], 2).astype("uint8"))
        if n.startswith("w_"):   # word pictures: trimmed, then centred in a square
            out = out.crop(out.getchannel("A").point(lambda v: 255 * (v > 24)).getbbox()); s = int(max(out.size) * 1.04); sq = Image.new("RGBA", (s, s)); sq.alpha_composite(out, ((s - out.width) // 2, (s - out.height) // 2)); out = sq.resize((224, 224), Image.LANCZOS)
        else: out.thumbnail((400, 620) if n == "rocket" else (440, 520) if n == "tree" else (300, 340), Image.LANCZOS)
        out.save(OUT / f"{n}.webp", quality=84, method=6)
    print("cut out", len(names))


def spots():
    where = {k: {side: [{a: [round(((w - z) / 2 + p[a][0] / 100 * z) / w * 100, 1), round((h * cy - z / 2 + (p[a][1] - (4 if a == "label" and i == 2 else 0)) / 100 * z) / h * 100, 1)] for a in p} for i, p in enumerate(v)] for side, (w, h, z, cy) in FRAME.items()} for k, v in SPOTS.items()}
    where["size"] = {side: [round(q / 100 * z / s * 100, 1) for q, s in ((31, w), (30, h), (15, w))] for side, (w, h, z, cy) in FRAME.items()}   # tap area and Pip, in percent
    (OUT / "spots.json").write_text(json.dumps(where))


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True); spots(); all_jobs = jobs(); want = sys.argv[1:]
    if "--cut" in want: want.remove("--cut"); todo = []
    else: todo = [j for j in all_jobs if (j["name"] in want if want else not (RAW / f"{j['name']}.png").exists())]
    if todo: make(todo)
    cut_out([j["name"] for j in all_jobs if (not want or j["name"] in want) and (RAW / f"{j['name']}.png").exists()])

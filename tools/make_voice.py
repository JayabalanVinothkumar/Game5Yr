#!/usr/bin/env python3
"""Records the voice-over for ../index.html and writes it into the page.

The voice is Kokoro (Apache-2.0), run locally. Each line becomes a small MP3 stored
inside index.html, so the games need no internet and sound the same on every device.

Setup:  pip install kokoro-onnx numpy   (and ffmpeg on the PATH)
        Put these two files in one folder:
        voices-v1.0.bin  from github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0
        model.onnx       from huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped (onnx/)
Run:    python make_voice.py <that folder> [clip ids to redo]

The model adds a faint extra syllable before and after what it is asked to say, which turns
"pan" into "a pan-uh". The timestamped model reports where each sound falls, so every clip is
cut to exactly the words asked for.
"""
import base64, json, pathlib, re, subprocess, sys
import numpy as np
from kokoro_onnx import Kokoro

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE.parent / "index.html"
NARRATOR, PIP = "bf_emma", "bf_lily"

NUM = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
       "fifteen sixteen seventeen eighteen nineteen twenty").split()

L = {}                      # clip id -> text for the narrator
for i, w in enumerate(NUM):
    L[f"n{i}"] = w.capitalize() + "."
    L[f"start{i}"] = f"Froggy is on number {w}."
for i in range(1, 7):
    L[f"fwd{i}"] = f"Hop forward {NUM[i]}! Where will Froggy land?"
    L[f"back{i}"] = f"Hop back {NUM[i]}! Where will Froggy land?"
for one, many in (("apple", "apples"), ("strawberry", "strawberries"), ("banana", "bananas")):
    for i in range(1, 11):
        L[f"feed_{one}{i}"] = f"Pip wants {NUM[i]} {one if i == 1 else many}."
L.update({
    # getting around
    "welcome": "Welcome to Pip's Island!",
    "map": "Where shall we go?",
    "easy": "Easy.", "medium": "Medium.", "hard": "Hard.",
    "pick_level": "Pick a level!",
    "locked": "Finish more games to grow this friend.",
    # game names
    "g_count": "Counting Cove.", "g_feed": "Feed Pip.", "g_math": "Froggy Sums.",
    "g_sounds": "Sound Bubbles.", "g_miss": "Missing Letter Train.", "g_spell": "Word Builder.",
    "g_odd": "Odd One Out.", "g_memory": "Memory Match.", "g_pattern": "Caterpillar Patterns.",
    "g_colour": "Balloon Pop.", "g_shape": "Shape Rocket.", "g_more": "More or Less.",
    # how to play
    "how_count": "How many can you see?",
    "how_feed": "Tap the food, then press the tick.",
    "how_sounds": "Pop the letter that makes this sound.",
    "how_miss": "Which letter is missing?",
    "how_spell": "Build the word!",
    "how_odd": "Which one is different?",
    "how_memory": "Find the pairs that match!",
    "how_pattern": "What colour comes next?",
    "how_shape": "Let's build a rocket!",
    "more": "Which side has more?", "fewer": "Which side has fewer?", "bigger": "Which number is bigger?",
    # helping
    "lets_count": "Let's count together!",
    "watch": "Watch me!",
    "too_many": "Oops, that's too many. Let's try again.",
    "not_enough": "Pip is still hungry!",
    "its_this": "It's this one. Tap it!",
    "try1": "Not quite. Have another go!", "try2": "Nearly! Try again.", "try3": "Good try! Look again.",
    # praise
    "yes1": "Well done!", "yes2": "You did it!", "yes3": "Brilliant!", "yes4": "That's right!",
    "yes5": "Super work!", "yes6": "Fantastic!", "yes7": "You're a star!", "yes8": "Lovely!",
    # rewards
    "round_done": "Hooray! You finished! Look at all your stars!",
    "next_level": "You are ready for the next level!",
    "blast": "Three, two, one, blast off!",
    "pod_grow": "Your seed pod is growing.",
    "pod_ready": "Your seed pod is ready. Tap it to open it!",
    "new_friend": "You found a new friend!",
    "house": "Welcome to Pip's house. Tap something to try it on!",
    "need_stars": "You need a few more stars for that one.",
    "bonus": "Catch the falling stars!",
    "bonus_done": "Great catching!",
    "nice_look": "Ooh, that looks lovely!",
})
for c in "red blue green yellow orange purple".split():
    L[f"pop_{c}"] = f"Pop all the {c} balloons!"
    L[f"c_{c}"] = c.capitalize() + "."
for s in "circle square triangle star heart rectangle oval diamond pentagon hexagon".split():
    L[f"find_{s}"] = f"Find the {s}."
    L[f"s_{s}"] = s.capitalize() + "!"
for f in "Tippy Nat Minty Poppy Spud Inny Boo Fizz Dot Pansy Taz Snip".split():
    L[f"f_{f.lower()}"] = f"This is {f}!"

ANCHOR = dict(s="sun", a="apple", t="tiger", i="insect", p="pig", n="nest", c="cat", e="egg", h="hat",
              r="rabbit", m="moon", d="dog", g="goat", o="octopus", u="umbrella", l="lemon", f="fish", b="bee")
WORDS = set(ANCHOR.values()) | set(
    "sat pat tap nap pan tan tip pit sip pin tin sap nip ant spin snap pins tips taps pans pats tans pint "
    "pain pant tins pants paint satin saint pains "
    "cat dog sun cup bus hat bee pig bed box fox fish tree frog star book duck moon apple horse lemon snake "
    "tiger zebra robot train "
    "banana grapes strawberry pineapple watermelon cherries".split())
for w in WORDS:
    L[f"w_{w}"] = w.capitalize() + "."
for ch, w in ANCHOR.items():
    L[f"as_{ch}"] = f"As in {w}."
L["w_strawberry"] = "Strawberry."

# Pip's own little shouts (higher, faster voice)
PIPSAY = {"p_hello": "Hello! I'm Pip!", "p_yum": "Yum!", "p_yippee": "Yippee!", "p_wow": "Wow!",
          "p_uhoh": "Uh oh!", "p_thanks": "Thank you! I'm full!", "p_letsgo": "Let's go!", "p_whee": "Whee!"}

# Letter sounds (phonics). Asked for a lone "sss" the model says a nonsense syllable, so each sound is
# cut out of a real word instead: phonemes, start and end in seconds at speed 0.6, stretch-to length.
SOUND = dict(s=("ðə sˈʌn.", .62, .75, .5), f=("ðə fˈʌn.", .61, .75, .5), m=("ðə mˈuːn.", .56, .70, .5),
             n=("ðə nˈɛst.", .60, .73, .5), l=("ðə lˈɛmən.", .62, .76, .45), r=("ðə ɹˈabɪt.", .60, .73, .32),
             a=("ðə hˈat.", .77, 1.02, .36), e=("ðə bˈɛd.", .76, 1.00, .36), i=("ðə sˈɪt.", .93, 1.08, .32),
             o=("ðə hˈɒt.", .84, 1.02, .34), u=("ðə kˈʌp.", .82, .99, .34),
             t=("ðə tˈʌb.", .71, .86, 0), p=("ðə pˈʌb.", .655, .82, 0), c=("ðə kˈʌb.", .61, .79, 0),
             h=("ðə hˈʌb.", .63, .84, 0), d=("ðə dˈʌb.", .70, .85, 0), g=("ðə ɡˈʌb.", .70, .85, 0),
             b=("ðə bˈʌb.", .675, .85, 0))
NAME = dict(a="ˈA", b="bˈiː", c="sˈiː", d="dˈiː", e="ˈiː", f="ˈɛf", g="ʤˈiː", h="ˈAʧ", i="ˈI", j="ʤˈA",
            k="kˈA", l="ˈɛl", m="ˈɛm", n="ˈɛn", o="ˈQ", p="pˈiː", q="kjˈuː", r="ˈɑː", s="ˈɛs", t="tˈiː",
            u="jˈuː", v="vˈiː", w="dˈʌbəljˌuː", x="ˈɛks", y="wˈI", z="zˈɛd")
RATE = 24000
CARRIER = "lˈɛts sˈeɪ, "        # short words and letter names are clearer said inside a sentence


class Voice:
    def __init__(self, folder):
        self.k = Kokoro(str(folder / "model.onnx"), str(folder / "voices-v1.0.bin"))
        self.vocab = self.k.tokenizer.vocab

    def raw(self, phonemes, voice, speed):
        """Returns the samples and the end time (in samples) of every phoneme."""
        ids = [0] + [self.vocab[c] for c in phonemes] + [0]
        style = self.k.voices[voice][len(phonemes)].astype(np.float32).reshape(1, 256)
        wave, dur = self.k.sess.run(None, {"input_ids": np.array([ids], np.int64), "style": style,
                                           "speed": np.array([speed], np.float32)})
        return wave[0], (np.cumsum(dur[0]) * 600).astype(int)

    def say(self, phonemes, voice, speed, carrier=""):
        phonemes = phonemes.strip()
        body = phonemes.rstrip(".!?")
        full = carrier + phonemes + (" ɡˈʊd." if carrier else "")
        wave, end = self.raw(full, voice, speed)
        first, last = len(carrier), len(carrier) + len(body)
        a = end[first] - int(.09 * RATE if carrier else .025 * RATE)
        b = end[last] + int(min((end[last + len(phonemes) - len(body)] - end[last]) * .7, .14 * RATE))
        return fade(wave[max(0, a):b], .012, .05)

    def sound(self, phonemes, a, b, length):
        x = self.raw(phonemes, NARRATOR, .6)[0][int(a * RATE):int(b * RATE)]
        if length:
            f = max(.25, (b - a) / length) ** .5
            x = np.frombuffer(subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af",
                 f"atempo={f},atempo={f}", "-f", "f32le", "-"], input=x.astype(np.float32).tobytes(),
                stdout=subprocess.PIPE, check=True).stdout, np.float32)
            return fade(x, .03, .08)
        return fade(x, .004, .06)


def fade(x, i, o):
    x = x.copy()
    i, o = int(i * RATE), int(o * RATE)
    x[:i] *= np.linspace(0, 1, i)
    x[-o:] *= np.linspace(1, 0, o)
    return x


def mp3(x, level=.11, extra=""):
    on = np.flatnonzero(np.abs(x) > np.abs(x).max() * .02)          # drop silence at both ends
    x = x[max(0, on[0] - 240):on[-1] + 480]
    loud = np.abs(x) > np.abs(x).max() * .1          # level by the voiced part, so all clips match
    x = x * level / np.sqrt((x[loud] ** 2).mean())
    x = np.tanh(x * 1.1) / 1.1
    af = extra + "aresample=24000,adelay=25,apad=pad_dur=0.05"
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                           "-af", af, "-c:a", "libmp3lame", "-b:a", "40k", "-write_xing", "0", "-id3v2_version", "0",
                           "-f", "mp3", "-"], input=x.astype(np.float32).tobytes(), stdout=subprocess.PIPE,
                          check=True).stdout


def main():
    v = Voice(pathlib.Path(sys.argv[1]))
    only = set(sys.argv[2:])
    html = PAGE.read_text(encoding="utf8")
    block = re.search(r'(<script id="voice-data" type="application/json">)(.*?)(</script>)', html, re.S)
    clips = json.loads(block.group(2) or "{}")
    text = lambda t: v.k.tokenizer.phonemize(t, "en-gb")
    jobs = {}
    for i, t in L.items():
        single = " " not in t
        jobs[i] = lambda t=t, c=CARRIER if single else "": mp3(v.say(text(t).replace("!", ".") if c else text(t), NARRATOR, .9, c))
    for i, t in PIPSAY.items():
        jobs[i] = lambda t=t: mp3(v.say(text(t), PIP, .85, ""), extra="asetrate=24000*1.25,")
    for c, a in SOUND.items():
        jobs["snd_" + c] = lambda a=a: mp3(v.sound(*a), .1)
    for c, p in NAME.items():
        jobs["ln_" + c] = lambda p=p: mp3(v.say(p + ".", NARRATOR, .9, CARRIER))
    clips = {i: b for i, b in clips.items() if i in jobs}
    for i, job in jobs.items():
        if i in only or (not only and i not in clips):
            clips[i] = base64.b64encode(job()).decode()
    data = json.dumps(clips, separators=(",", ":"), sort_keys=True).replace('","', '",\n"')
    PAGE.write_text(html[:block.start(2)] + data + html[block.end(2):], encoding="utf8")
    print(len(clips), "clips,", len(data) // 1024, "KB")


if __name__ == "__main__":
    main()

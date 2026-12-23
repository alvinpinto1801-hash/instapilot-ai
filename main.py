import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

import edge_tts
from google import genai
from PIL import Image, ImageDraw, ImageFont

OUT = Path("dist")
W, H = 1080, 1920
VOICE = os.environ.get("EDGE_TTS_VOICE", "en-US-AndrewNeural")
PRIMARY_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODEL = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
TRANSIENT_STATUS_CODES = {500, 502, 503, 504}


def cmd(args):
    subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def font(size, bold=False):
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(path, size)


def wrap(draw, text, f, width):
    lines, current = [], ""
    for word in str(text).split():
        test = (current + " " + word).strip()
        if draw.textbbox((0, 0), test, font=f)[2] <= width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_lines(draw, text, x, y, f, fill, width, spacing=1.25, max_lines=5):
    lines = wrap(draw, text, f, width)[:max_lines]
    for line in lines:
        draw.text((x, y), line, font=f, fill=fill, stroke_width=0)
        y += int(f.size * spacing)
    return y


def make_presenter(draw, scene_no):
    # Original, illustrated masked Indian sales creator. Gesture changes by scene.
    cx, cy = 760, 1250
    # soft spotlight
    draw.ellipse((470, 880, 1050, 1630), fill=(25, 34, 49))
    # hoodie / shoulders
    draw.rounded_rectangle((555, 1260, 965, 1775), radius=150, fill=(34, 49, 69), outline=(255, 135, 35), width=8)
    draw.polygon([(610, 1320), (760, 1450), (910, 1320), (965, 1770), (555, 1770)], fill=(27, 39, 57))
    # neck
    draw.rounded_rectangle((700, 1175, 820, 1370), radius=42, fill=(176, 112, 78))
    # ears and face
    draw.ellipse((570, 1000, 665, 1155), fill=(176, 112, 78))
    draw.ellipse((855, 1000, 950, 1155), fill=(176, 112, 78))
    draw.ellipse((615, 860, 905, 1240), fill=(194, 132, 95), outline=(20, 24, 32), width=7)
    # hair
    draw.pieslice((600, 815, 920, 1100), 180, 360, fill=(22, 23, 28))
    draw.rounded_rectangle((625, 900, 895, 975), radius=38, fill=(22, 23, 28))
    # eyebrows and eyes
    draw.line((670, 1045, 725, 1035), fill=(35, 25, 22), width=12)
    draw.line((795, 1035, 850, 1045), fill=(35, 25, 22), width=12)
    draw.ellipse((680, 1055, 715, 1095), fill=(18, 22, 29))
    draw.ellipse((805, 1055, 840, 1095), fill=(18, 22, 29))
    draw.ellipse((690, 1060, 700, 1070), fill=(255, 255, 255))
    draw.ellipse((815, 1060, 825, 1070), fill=(255, 255, 255))
    # signature dark face mask
    draw.rounded_rectangle((642, 1090, 878, 1200), radius=42, fill=(15, 22, 31), outline=(255, 139, 36), width=6)
    draw.arc((660, 1100, 860, 1190), 5, 175, fill=(76, 91, 109), width=5)
    # hoodie strings and logo
    draw.line((730, 1370, 715, 1500), fill=(220, 225, 232), width=7)
    draw.line((790, 1370, 805, 1500), fill=(220, 225, 232), width=7)
    draw.rounded_rectangle((700, 1530, 820, 1600), radius=20, fill=(255, 130, 25))
    draw.text((716, 1547), "SD", font=font(34, True), fill=(20, 22, 28))
    # expressive hand/gesture
    if scene_no % 3 == 1:
        draw.line((610, 1400, 480, 1240), fill=(176, 112, 78), width=58)
        draw.ellipse((435, 1190, 520, 1280), fill=(194, 132, 95))
    elif scene_no % 3 == 2:
        draw.line((910, 1400, 1000, 1190), fill=(176, 112, 78), width=58)
        draw.ellipse((955, 1135, 1040, 1220), fill=(194, 132, 95))
    else:
        draw.line((610, 1450, 500, 1500), fill=(176, 112, 78), width=58)
        draw.ellipse((455, 1460, 540, 1545), fill=(194, 132, 95))


def make_scene(scene_no, headline, screen_text, path):
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / H
        c = (int(10 + 8*t), int(15 + 12*t), int(26 + 18*t))
        for x in range(W):
            px[x, y] = c
    d = ImageDraw.Draw(im)
    d.ellipse((690, 700, 1320, 1360), fill=(34, 37, 48))
    d.rounded_rectangle((48, 48, W-48, H-48), radius=48, outline=(255, 130, 25), width=5)
    d.text((92, 105), "SalesDecoded", font=font(54, True), fill=(255, 255, 255))
    d.text((94, 180), "REAL TALK FOR REAL SALESPEOPLE", font=font(24, True), fill=(255, 155, 48))
    d.line((94, 245, 986, 245), fill=(77, 83, 96), width=3)
    d.rounded_rectangle((92, 330, 520, 395), radius=24, fill=(255, 130, 25))
    d.text((120, 344), f"SALES REALITY CHECK  /  {scene_no:02d}", font=font(23, True), fill=(20, 22, 28))
    y = draw_lines(d, headline.upper(), 95, 465, font(62, True), (255, 255, 255), 570, 1.18, 5)
    y += 36
    d.rounded_rectangle((88, y, 630, y + 300), radius=32, fill=(27, 35, 49), outline=(73, 88, 109), width=3)
    draw_lines(d, screen_text, 122, y + 42, font(37, True), (255, 174, 82), 465, 1.32, 6)
    make_presenter(d, scene_no)
    d.rounded_rectangle((94, 1740, 986, 1820), radius=28, fill=(255, 130, 25))
    d.text((132, 1760), "FOLLOW @salesdecoded.daily", font=font(31, True), fill=(20, 22, 28))
    im.save(path, quality=94)


def generate_reel_content(client, prompt):
    try:
        response = client.interactions.create(model=PRIMARY_MODEL, input=prompt)
        print(f"Content generated with {PRIMARY_MODEL}.")
        return response.output_text
    except Exception as exc:
        status = getattr(exc, "code", getattr(exc, "status_code", None))
        try:
            status = int(status)
        except (TypeError, ValueError):
            status = None
        if status not in TRANSIENT_STATUS_CODES or FALLBACK_MODEL == PRIMARY_MODEL:
            raise
        print(f"{PRIMARY_MODEL} returned HTTP {status}; trying {FALLBACK_MODEL}.")
        response = client.interactions.create(model=FALLBACK_MODEL, input=prompt)
        return response.output_text


def extract_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", raw, flags=re.I)
    return json.loads(raw)


async def make_voice(text, path):
    # Edge TTS occasionally closes a connection before returning audio.
    # Retry briefly, then rotate through neutral US voices.
    voices = [VOICE, "en-US-GuyNeural", "en-US-JennyNeural", "en-US-AriaNeural"]
    last_error = None
    for voice in dict.fromkeys(voices):
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(
                    text=text, voice=voice, rate="+14%", pitch="+0Hz"
                )
                await communicate.save(str(path))
                print(f"VOICE_USED={voice}")
                return
            except Exception as exc:
                last_error = exc
                print(f"Voice {voice} attempt {attempt + 1} failed: {exc}")
                await asyncio.sleep(2 * (attempt + 1))
    raise RuntimeError(f"All Edge TTS voices failed: {last_error}")


def duration_of(path):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True
    ).strip())


def fetch_market_context():
    """Fetch a small set of recent US business and sales headlines for timely ideas."""
    import urllib.request
    import xml.etree.ElementTree as ET
    from urllib.parse import quote

    queries = [
        "United States business retail technology AI sales market",
        "US business hiring economy consumer spending sales trends",
    ]
    items = []
    for query in queries:
        url = "https://news.google.com/rss/search?q=" + quote(query) + "&hl=en-US&gl=US&ceid=US:en"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=12) as response:
                root = ET.fromstring(response.read())
            for item in root.findall(".//item")[:5]:
                title = (item.findtext("title") or "").strip()
                source = (item.findtext("source") or "").strip()
                pubdate = (item.findtext("pubDate") or "").strip()
                if title:
                    items.append(f"- {title} | {source} | {pubdate}")
        except Exception as exc:
            print(f"Market news feed unavailable: {exc}")
    return "\\n".join(dict.fromkeys(items))[:5000]


def main():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY is missing from GitHub Actions secrets.")
    OUT.mkdir(exist_ok=True)
    client = genai.Client(api_key=key)
    market_context = fetch_market_context()
    today = __import__("datetime").date.today().isoformat()
    prompt = f"""
Create an original funny, useful 25-35 second Instagram Reel for SalesDecoded.
Audience: SDRs, BDRs, account executives, sales managers and people building a sales career, especially in the United States.
Today's date: {today}.
Recent US business headlines to consider (use only if relevant):
{market_context}

Choose ONE timely angle from current US business news, consumer behaviour, technology, hiring, AI, retail, business spending, or a relevant upcoming US holiday. If the headlines are weak or unrelated to sales, choose a genuinely useful evergreen sales lesson instead. Never invent a breaking-news event, statistic, company announcement, or source. If using a headline, accurately explain the sales lesson and name the source in the caption.
Rotate topics. Do not default to cold calling every time. Cover prospecting, cold calls, discovery, objections, follow-up, negotiation, closing, pipeline hygiene, CRM, sales career advice, AI in sales, buyer behaviour, and relatable sales humour.
Voice: neutral international English accent, fluent and conversational, friendly and confident. Speak at a lively natural pace. Use contractions and everyday phrasing, varied intonation and short natural pauses. Avoid robotic delivery and corporate presenter cadence.
Humour: relatable sales-floor humour, light sarcasm, never insulting prospects.
Exactly 5 scenes. Each voiceover should flow naturally into the next. Use punchy spoken lines with natural contractions, varied sentence lengths and conversational transitions. 1-2 short spoken sentences per scene.
Scene 1 must have a strong hook. No fake statistics. Avoid generic motivational language.
End the caption with a natural invitation to follow @salesdecoded.daily and, where a business needs B2B lead generation, market research, cold calling, email campaigns, LinkedIn outreach or appointment setting, visit https://www.vereviq.com/ and contact Alvin Pinto.
Return ONLY valid JSON:
{{"title":"short title","scenes":[{{"headline":"short punchy headline","screen_text":"one short supporting line","voiceover":"spoken words"}}],"caption":"short conversational Instagram caption with a question","hashtags":["#Sales","#SalesTips"]}}
"""
    data = extract_json(generate_reel_content(client, prompt))
    scenes = data.get("scenes", [])
    if len(scenes) != 5:
        raise ValueError("Expected exactly 5 scenes from Gemini.")
    clips = []
    for i, scene in enumerate(scenes, 1):
        image = OUT / f"scene_{i:02d}.png"
        audio = OUT / f"voice_{i:02d}.mp3"
        clip = OUT / f"clip_{i:02d}.mp4"
        make_scene(i, scene["headline"], scene["screen_text"], image)
        asyncio.run(make_voice(scene["voiceover"], audio))
        duration = duration_of(audio) + 0.45
        vf = "zoompan=z='min(zoom+0.00065,1.035)':d=1:s=1080x1920:fps=30,format=yuv420p"
        cmd(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(image),
             "-i", str(audio), "-vf", vf, "-t", str(duration), "-r", "30",
             "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(clip)])
        clips.append(clip)
    concat_file = OUT / "clips.txt"
    concat_file.write_text("".join(f"file '{p.name}'\n" for p in clips))
    cmd(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-c", "copy", "-movflags", "+faststart", str(OUT / "salesdecoded_reel.mp4")])
    caption = data.get("caption", "").strip()
    hashtags = " ".join(data.get("hashtags", []))
    (OUT / "caption.txt").write_text(caption + "\n\n" + hashtags + "\n")
    (OUT / "reel_script.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print("REEL_READY=dist/salesdecoded_reel.mp4")
    print("CAPTION_READY=dist/caption.txt")
    print(f"VOICE_USED={VOICE}")


if __name__ == "__main__":
    main()

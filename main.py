import json
import os
import subprocess
from pathlib import Path
from google import genai
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont

OUT = Path("dist")
W, H = 1080, 1920

def cmd(args):
    subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def font(size, bold=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, size)

def wrap(draw, text, f, width):
    lines, current = [], ""
    for word in text.split():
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

def make_slide(n, headline, copy, path):
    im = Image.new("RGB", (W, H), (12, 12, 15))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((48, 48, W-48, H-48), radius=42, outline=(255, 112, 0), width=5)
    d.text((100, 115), "SalesDecoded", font=font(50, True), fill=(255,255,255))
    d.text((100, 190), "LEARN  .  LAUGH  .  GROW", font=font(25, True), fill=(255,160,20))
    d.line((100, 270, W-100, 270), fill=(80,65,55), width=3)
    d.text((100, 355), "SALES PLAYBOOK  /  %02d" % n, font=font(28, True), fill=(255,190,35))
    y = 510
    for line in wrap(d, headline.upper(), font(76, True), W-200):
        d.text((100,y), line, font=font(76,True), fill=(255,255,255)); y += 98
    y += 55
    for line in wrap(d, copy, font(56, True), W-200):
        d.text((100,y), line, font=font(56,True), fill=(255,130,15)); y += 82
    d.rounded_rectangle((100,H-260,W-100,H-190), radius=24, fill=(35,28,22))
    d.text((135,H-245), "FOLLOW @salesdecoded.daily", font=font(31,True), fill=(255,190,35))
    im.save(path)

PRIMARY_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
FALLBACK_MODEL = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
TRANSIENT_STATUS_CODES = {500, 502, 503, 504}

def generate_reel_content(client, prompt):
    try:
        response = client.interactions.create(model=PRIMARY_MODEL, input=prompt)
        print(f"Gemini generation succeeded with {PRIMARY_MODEL}.")
        return response.output_text
    except Exception as exc:
        status = getattr(exc, "code", getattr(exc, "status_code", None))
        try:
            status = int(status)
        except (TypeError, ValueError):
            status = None

        if status not in TRANSIENT_STATUS_CODES or FALLBACK_MODEL == PRIMARY_MODEL:
            raise

        print(
            f"Primary model {PRIMARY_MODEL} returned HTTP {status}. "
            f"Trying fallback model {FALLBACK_MODEL}."
        )
        response = client.interactions.create(model=FALLBACK_MODEL, input=prompt)
        print(f"Gemini generation succeeded with fallback {FALLBACK_MODEL}.")
        return response.output_text

def main():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY is missing from GitHub Actions secrets.")
    client = genai.Client(api_key=key)
    prompt = """
Return ONLY valid JSON for an original 25-35 second Instagram Reel for SalesDecoded.
Topic: how to open a cold call naturally without sounding scripted.
Audience: global salespeople, SDRs, BDRs and account executives.
Tone: conversational, practical, simple English, not salesy.
Use exactly 5 scenes. Scene 1 needs a strong hook. No invented statistics.
JSON structure:
{"title":"short title","scenes":[{"headline":"short on-screen headline","screen_text":"short readable copy","voiceover":"spoken words"}],"caption":"Instagram caption with engagement prompt","hashtags":["#Sales","#ColdCalling"]}
"""
    output_text = generate_reel_content(client, prompt)
    data = json.loads(output_text.strip())
    scenes = data.get("scenes", [])
    if len(scenes) != 5:
        raise ValueError("Expected exactly 5 scenes from Gemini.")
    OUT.mkdir(exist_ok=True)
    clips, audios = [], []
    for i, s in enumerate(scenes, 1):
        image = OUT / ("scene_%02d.png" % i)
        audio = OUT / ("voice_%02d.mp3" % i)
        clip = OUT / ("clip_%02d.mp4" % i)
        make_slide(i, s["headline"], s["screen_text"], image)
        gTTS(text=s["voiceover"], lang="en").save(str(audio))
        duration = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(audio)], text=True).strip()) + 0.4
        cmd(["ffmpeg","-y","-loop","1","-framerate","30","-i",str(image),"-t",str(duration),"-vf","scale=1080:1920,format=yuv420p","-r","30","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(clip)])
        clips.append(clip); audios.append(audio)
    (OUT/"clips.txt").write_text("".join("file '%s'\n" % p.name for p in clips))
    (OUT/"audio.txt").write_text("".join("file '%s'\n" % p.name for p in audios))
    cmd(["ffmpeg","-y","-f","concat","-safe","0","-i",str(OUT/"clips.txt"),"-c","copy",str(OUT/"silent.mp4")])
    cmd(["ffmpeg","-y","-f","concat","-safe","0","-i",str(OUT/"audio.txt"),"-c:a","libmp3lame","-q:a","4",str(OUT/"voiceover.mp3")])
    cmd(["ffmpeg","-y","-i",str(OUT/"silent.mp4"),"-i",str(OUT/"voiceover.mp3"),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",str(OUT/"salesdecoded_reel.mp4")])
    (OUT/"caption.txt").write_text(data.get("caption","") + "\n\n" + " ".join(data.get("hashtags",[])) + "\n")
    (OUT/"reel_script.json").write_text(json.dumps(data, indent=2))
    print("REEL_READY=dist/salesdecoded_reel.mp4")
    print("CAPTION_READY=dist/caption.txt")

if __name__ == "__main__":
    main()

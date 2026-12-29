"""Generate the Studio terminal mark at Windows shell and taskbar sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent
def render(size):
    scale = 4
    side = size * scale
    img = Image.new("RGBA", (side, side))
    def px(v):
        return round(v * side / 256)
    def rounded(box, radius, color):
        ImageDraw.Draw(img).rounded_rectangle(tuple(map(px,box)),px(radius),color)
    def gradient(box, radius, start, end):
        mask = Image.new("L",img.size)
        ImageDraw.Draw(mask).rounded_rectangle(tuple(map(px,box)),px(radius),255)
        colors = Image.new("RGB",(1,side))
        for y in range(side):
            colors.putpixel((0,y),tuple(round(a+(b-a)*y/side) for a,b in zip(start,end)))
        img.paste(colors.resize(img.size),(0,0),mask)
    gradient((8,12,248,244),55,(101,227,255),(57,87,241))
    gradient((18,23,238,230),46,(39,60,116),(10,16,48))
    if size >= 32:
        for x,color in [(49,"#65f6d5"),(73,"#75bffe"),(97,"#788dea")]:
            rounded((x,48,x+13,61),6,color)
    def stroke(points,width,color):
        d=ImageDraw.Draw(img)
        d.line([(px(x),px(y)) for x,y in points],fill=color,width=px(width),joint="curve")
        for x,y in points:
            r=width/2
            rounded((x-r,y-r,x+r,y+r),r,color)
    y=138 if size>=32 else 126
    stroke([(66,y-43),(111,y),(66,y+43)],24 if size>=32 else 29,"#f7fbff")
    stroke([(142,y+42),(191,y+42)],24 if size>=32 else 29,"#50f5cb")
    return img.resize((size,size),Image.Resampling.LANCZOS)

if __name__ == "__main__":
    images=[render(s) for s in (16,20,24,32,40,48,64,96,128,256)]
    images[-1].save(root/"LabDeskStudio.ico",sizes=[i.size for i in images],append_images=images[:-1])
    images[-2].save(root/"Studio.png")

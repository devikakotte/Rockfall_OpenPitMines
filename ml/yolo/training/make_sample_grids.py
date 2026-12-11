import sys, random
from pathlib import Path
from PIL import Image, ImageDraw
random.seed(1)
def draw(base, names, n, out, size=360):
    imgs = sorted((base/"train"/"images").glob("*.jpg"))
    sel = random.sample(imgs, n)
    tiles=[]
    for p in sel:
        I = Image.open(p).convert("RGB"); W,H = I.size
        d = ImageDraw.Draw(I)
        lab = (base/"train"/"labels"/(p.stem+".txt")).read_text().split("\n")
        cnt=0
        for l in lab:
            q=l.split()
            if len(q)!=5: continue
            c=int(q[0]); x,y,w,h=map(float,q[1:]); cnt+=1
            col=["red","yellow","cyan"][c%3]
            d.rectangle([(x-w/2)*W,(y-h/2)*H,(x+w/2)*W,(y+h/2)*H],outline=col,width=max(2,W//300))
        I=I.resize((size,int(size*H/W)) if H<=W else (int(size*W/H),size)); 
        t=Image.new("RGB",(size,size),"black"); t.paste(I,(0,0)); ImageDraw.Draw(t).text((4,4),f"{cnt} boxes {W}x{H}",fill="white"); tiles.append(t)
    cols=3; rows=(n+cols-1)//cols
    g=Image.new("RGB",(cols*size,rows*size))
    for i,t in enumerate(tiles): g.paste(t,((i%cols)*size,(i//cols)*size))
    g.save(out)
R=Path("datasets/raw/datasets")
draw(R/"RockfallDetection/RockfallDetection",["normal","rockfall"],6,"reports/sample_rockfall.jpg")
draw(R/"OpenPitMines/OpenPitMines",["crack","debris"],6,"reports/sample_openpit.jpg")
draw(R/"open-pit-rock-chunks/open-pit-rock-chunks",["1"],6,"reports/sample_chunks.jpg")

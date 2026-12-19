"""Draw original vector figures from the API design and checked aggregate tables.
OpenAI Codex (GPT-6) assisted with the drawing code. Requires ReportLab for rendering only.
"""
from pathlib import Path
from decimal import Decimal as D
import json
import math
import sys
import io
import runpy

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONTS = Path(reportlab.__file__).resolve().parent / "fonts"
for face, name in [("regular", "Vera.ttf"), ("bold", "VeraBd.ttf")]:
    pdfmetrics.registerFont(TTFont(face, str(FONTS / name)))
INK, NAVY, GRAY = "#25282B", "#365D78", "#4B5054"
RED, SOFT, PALE = "#87343F", "#E5E9EC", "#F1F3F4"
STEEL, MID, FAINT = "#596C78", "#788791", "#DDE1E4"
WHITE = "#FFFFFF"
WIDTH = 408


class Figure:
    def __init__(self, title, height):
        self.height = height
        self.stream = io.BytesIO()
        self.c = canvas.Canvas(self.stream, pagesize=(WIDTH, height), invariant=1,
                               initialFontName="regular", initialFontSize=10)
        self.c.setTitle(title)
        self.c.setAuthor("ScoreRuleDiff")
        self.extents = []

    def text(self, x, y, s, size=10, face="regular", color=INK, anchor="left", maxw=400):
        width = pdfmetrics.stringWidth(s, face, size)
        left = x - {"left": 0, "center": .5, "right": 1}[anchor] * width
        if width > maxw + .02 or left < 0 or left + width > WIDTH or y < size*.7 or y + 1.5 > self.height:
            raise ValueError((s, round(width, 1), maxw, x, y))
        if any(ord(ch) not in pdfmetrics.getFont(face).face.charWidths for ch in s):
            raise ValueError("missing character in vector graphic")
        self.c.setFillColor(HexColor(color))
        self.c.setFont(face, size)
        self.c.drawString(left, self.height-y, s)
        self.extents.append((left, y-size*.74, left+width, y+size*.16))

    def line(self, x1, y1, x2, y2, color=GRAY, width=.8):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(width)
        self.c.line(x1, self.height-y1, x2, self.height-y2)

    def arrow(self, x1, y1, x2, y2, color=GRAY):
        self.line(x1, y1, x2, y2, color, 1)
        angle = math.atan2(y2-y1, x2-x1)
        for a in (angle-.46, angle+.46):
            self.line(x2, y2, x2-5*math.cos(a), y2-5*math.sin(a), color, 1)

    def rect(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, self.height-y-h, w, h, stroke=0, fill=1)

    def point(self, x, y, color, square=False):
        if square:
            self.rect(x-3, y-3, 6, 6, color)
        else:
            self.c.setFillColor(HexColor(color))
            self.c.circle(x, self.height-y, 3.55, stroke=0, fill=1)

    def finish(self):
        for i, (x, y, r, b) in enumerate(self.extents):
            for X, Y, R, B in self.extents[:i]:
                if min(b, B) > max(y, Y)+.8 and min(r, R) > max(x, X)+.6:
                    raise ValueError(("overlap", i))
        self.c.showPage()
        self.c.save()
        return self.stream.getvalue()


def architecture():
    f = Figure("From fixed scores to saved runs and paired checks", 187)
    centers = (64, 204, 344)
    for x, title, api, detail in zip(centers,
            ("Validation or cutoff", "Target scores", "Optional labels"),
            ("freeze", "apply", "evaluate"), ("Policy", "Decisions + weights", "Run + optional metrics")):
        f.text(x, 10, title, 9.7, "bold", INK, "center", 124)
        f.arrow(x, 14, x, 24, STEEL)
        f.rect(x-61, 28, 122, 36, PALE)
        f.rect(x-61, 28, 122, 1.7, NAVY)
        f.text(x, 43, api, 11, "bold", NAVY, "center", 117)
        f.text(x, 57, detail, 9.3, "regular", GRAY, "center", 117)
    for x in (128,268):
        f.arrow(x,46,x+12,46)
    f.arrow(344,66,344,77)
    f.rect(3,80,402,36,NAVY)
    f.text(204,94,"Saved run",10.6,"bold",WHITE,"center",180)
    f.text(204,109,"record.json     /     policy.json     /     rows.csv     /     metrics.csv",
           9.7,"regular",WHITE,"center",394)
    for x, api, args, detail in zip(centers, ("replay","compare","contrast_bounds"),
            ("Run and inputs","Two matched runs","Two rules, one budget"),
            ("Check and recompute","Trace changes by ID","Bound error differences")):
        f.arrow(x,119,x,130,STEEL)
        f.rect(x-61,133,122,52,PALE)
        f.rect(x-61,133,122,1.7,RED if api=="contrast_bounds" else MID)
        f.text(x,149,api,10.4,"bold",NAVY,"center",118)
        f.text(x,164,args,9.2,"regular",INK,"center",117)
        f.text(x,177,detail,9.0,"regular",GRAY,"center",118)
    return f.finish()


def gross(data):
    f = Figure("Decomposing net changes in residual error counts", 154)
    for x, heading, align in ((2,"Source","left"),(118,"Decrease","right"),(213,"Contributions","center"),
                              (332,"Increase","right"),(406,"Net","right")):
        f.text(x,11,heading,9.6,"bold",NAVY,align,90)
    f.line(2,17,406,17,MID)
    zero = 215
    scale = .076
    for tick in (-1000,-500,0,500):
        x=zero+scale*tick
        f.line(x,21,x,129,STEEL if not tick else FAINT,.85 if not tick else .55)
        f.text(x,143,format(tick,"+,") if tick else "0",8.6,"regular",GRAY,"center",39)
    for i, row in enumerate(data["contributors"][:2]):
        assert (row["cohort"], row["left"], row["right"]) == (
            ("Mammography","fold0","fold1") if i==0 else ("ED","Random","Closest"))
        for j, m in enumerate(("fn","fp")):
            y=32+26*j+60*i
            f.text(2,y+3,("CMMD" if not i else "ED"),9.8,"bold",INK,"left",37)
            f.text(42,y+3,m.upper(),9.4,"regular",GRAY,"left",15)
            minus,plus,net = [D(row[m+"_"+k]) for k in ("decreases","increases","net_metric")]
            assert abs(plus-minus-net)<D("1e-9")
            nf = ",.0f" if not i else ",.2f"
            f.text(118,y+3,format(minus,nf),9.5,"regular",INK,"right",54)
            f.text(332,y+3,format(plus,nf),9.5,"regular",INK,"right",48)
            f.text(406,y+3,format(net,"+"+nf),10.0,"bold",RED if net>0 else INK,"right",65)
            left=scale*float(minus)
            right=scale*float(plus)
            assert left < 90 and right < 65
            f.rect(zero-left,y-4.6,left,9.2,NAVY)
            f.rect(zero,y-4.6,right,9.2,MID)
    f.line(2,75,406,75,FAINT,.75)
    f.line(124,130,278,130,MID,.65)
    return f.finish()


def intervals(data):
    f = Figure("ED residual FP count under Highest minus Closest", 155)
    for x,t,anchor in ((2,"Rate","left"),(104,"Range","right"),(191,"Highest - Closest","center"),
                       (312,"Mean","right"),(405,"P(diff < 0)","right")):
        f.text(x,11,t,9.7,"bold",NAVY,anchor,132)
    f.line(2,17,406,17,MID)
    def x(v):
        return 118+(float(v)+300)*(146/700)
    for v in (-200,0,200,400):
        f.line(x(v),23,x(v),106,FAINT if v else GRAY,.65 if v else .95)
        f.text(x(v),118,format(v,"+d") if v else "0",8.4,"regular",GRAY,"center",30)
    values=data["ed_summary"]
    for i,z in enumerate(values):
        y=35+i*29
        lo,hi,avg = map(D,(z["lower"],z["upper"],z["mean"]))
        p=D(z["strict_reversal"])
        assert -300<=lo<0<avg<hi<=400
        f.text(2,y+3,f"{100*D(z['rate']):.0f}%",10,"bold",INK,"left",34)
        f.text(104,y+3,f"[{lo}, +{hi}]",9.1,"regular",INK,"right",67)
        f.line(x(lo),y,x(hi),y,NAVY,1.8)
        for v in (lo,hi):
            f.line(x(v),y-4,x(v),y+4,NAVY,1.2)
        f.point(x(avg),y,NAVY)
        f.text(312,y+3,f"{avg:.2f}",9.4,"regular",INK,"right",38)
        if p>=D("0.001"):
            f.text(405,y+3,f"{p:.6f}",10,"bold",RED,"right",84)
        else:
            sig,exp=f"{p:.4E}".split("E")
            f.text(389,y+3,sig+" × 10",9.6,"bold",INK,"right",72)
            f.text(390,y-1.6,str(int(exp)),7.8,"bold",INK,"left",17)
    f.line(2,127,406,127,FAINT,.7)
    f.line(4,141,25,141,NAVY,1.7)
    f.text(30,144,"Attainable range",9.1,"regular",GRAY,"left",92)
    f.point(126,141,NAVY)
    f.text(135,144,"Mean",9.1,"regular",GRAY,"left",40)
    f.text(405,144,"Negative values favor Highest",9.1,"regular",GRAY,"right",207)
    return f.finish()


def cost():
    calc=runpy.run_path(str(Path(__file__).with_name("verify_cost.py")))["calculate"]
    records = calc()
    f = Figure("Elapsed time and peak working set relative to custom baselines", 222)
    for x,t,anchor in ((2,"Rows","left"),(43,"Pair","left"),(78,"Build","left"),
                       (189,"Time saving","center"),(337,"Peak memory saving","center")):
        f.text(x,11,t,9.8,"bold",NAVY,anchor,132)
    f.line(2,17,406,17,MID)
    for start in (130,275):
        for v in (0,5,10,15):
            x=start+5.2*v
            f.line(x,22,x,196,STEEL if v==0 else FAINT,.85 if v==0 else .6)
            f.text(x,210,str(v)+"%",8.6,"regular",GRAY,"center",24)
    for i,(n,l) in enumerate([("100000","Random"),("100000","Closest"),
                              ("1000000","Random"),("1000000","Closest")]):
        y=32+i*45
        f.text(2,y+11,"100k" if n=="100000" else "1M",9.8,"bold",INK,"left",38)
        f.text(43,y+11,"R/C" if l=="Random" else "C/HB",9.4,"regular",INK,"left",33)
        if i:
            f.line(2,y-14,406,y-14,FAINT,.7)
        for j,build in enumerate(("public","enhanced")):
            row,=[v for v in records if v["n"]==n and v["left"]==l and v["build"]==build]
            yc=y+17*j
            base = NAVY if j else STEEL
            f.text(78,yc+3,"Local" if j else "Core",9.1,"bold" if j else "regular",base,"left",34)
            for m,start,end in (("time",130,260),("peak",275,406)):
                saving=float(row[m]["saving_pct"])
                assert -2 <= saving <= 15
                x=start+5.2*saving
                col=RED if saving<0 else base
                f.line(start,yc,x,yc,col,1.65)
                f.point(x,yc,col,square=not j)
                f.text(end,yc+3,f"{saving:.2f}%",9.35,"bold" if j or saving<0 else "regular",
                       RED if saving<0 else INK,"right",48)
    return f.finish()


def render():
    data=json.loads(Path(__file__).with_name("aggregate_data.json").read_bytes())
    return [architecture(),gross(data),intervals(data),cost()]


if __name__ == "__main__":
    dest=Path(sys.argv[1]) if len(sys.argv)==2 else Path("figures")
    results=render()
    dest.mkdir(exist_ok=False,parents=True)
    for i,blob in enumerate(results,1):
        with (dest/f"Figure_{i:02d}.pdf").open("xb") as f:
            f.write(blob)
    print("Wrote four vector PDFs")

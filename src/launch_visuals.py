"""Focused openers and evidence-led payoffs for the Week 1 stories."""
from __future__ import annotations

from .launch_pack import AMZN_35, AMZN_SALES, AI_RACE, AUTO_PROFIT, DOG, FEES, NVDA_WEALTH, SBUX_RECEIPT
from .runtime import FPS
from .story_edits import GAP, RETAIL_PRICE
from .typography import paint_text

WHITE, QUIET = "#F4F7FF", "#AEBED4"


def _cash(value, symbol="$"):
    return f"{symbol}{value:,.0f}"


class Canvas:
    def __init__(self, draw, stage, accent):
        self.draw, self.stage, self.accent = draw, stage, accent
        self.left, self.right = stage.left, stage.right

    def text(self, label, top, bottom, size, fill=WHITE, *, lines=1, center=False):
        y, s = self.stage.y, self.stage.s
        paint_text(self.draw, (self.left, y(top), self.right, y(bottom)), label, s(size), fill,
                   lines=lines, center=center)

    def evidence(self, source, method):
        self.text(source, .555, .590, 33, QUIET)
        self.text(method, .596, .636, 37, WHITE, lines=2)

    def line(self, at):
        y = self.stage.y(at)
        self.draw.line((self.left,y,self.right,y),fill="#536077",width=self.stage.s(3))

    def bars(self, rows, *, start=.23, step=.15):
        maximum = max(value for _,value,_ in rows)
        y, s = self.stage.y, self.stage.s
        for index, (name,value,label) in enumerate(rows):
            top = start + index*step
            self.text(name,top,top+.035,48,QUIET)
            self.text(label,top+.04,top+.10,92,self.accent if index==0 else WHITE)
            line_y = y(top+.11)
            self.draw.line((self.left,line_y,self.right,line_y),fill="#26344A",width=s(8))
            end = self.left+round((self.right-self.left)*value/maximum)
            self.draw.line((self.left,line_y,end,line_y),fill=self.accent if index==0 else "#A6B8CF",width=s(8))

    def car(self, x, y, width, fill):
        h = width*.39
        self.draw.polygon(((x,y+h*.7),(x+width*.19,y+h*.54),(x+width*.35,y+h*.16),
                           (x+width*.72,y+h*.16),(x+width*.88,y+h*.54),(x+width,y+h*.66),
                           (x+width,y+h*.91),(x,y+h*.91)),fill=fill)
        for i in (.22,.77):
            cx,r=x+width*i,width*.087
            self.draw.ellipse((cx-r,y+h-r,cx+r,y+h+r),fill=fill)


OPENERS = {
    "Apple": (f"${GAP:,}", "The iPhone price gap", "What is left after the estimated build?"),
    "Nvidia": ("$1,000", "A phone or a stock?", "Nvidia investment · Jan 2016"),
    "Starbucks": ("$100", "What your coffee pays for", "Starbucks FY2025 revenue"),
    "Costco": ("$1.50", "What keeps lunch this cheap?", "Costco’s U.S. hot dog and drink combo"),
    "OpenAI": ("100M", "How fast did ChatGPT get there?", "Estimated monthly users"),
}
ALT_QUESTIONS = {
    "Apple": (f"Inside a ${RETAIL_PRICE:,} iPhone", "How much does it cost to build?"),
    "Nvidia": ("Skip the 2016 iPhone?", "Put the money into Nvidia instead."),
    "Starbucks": ("The $100 coffee receipt", "Which cost takes the biggest cut?"),
    "Costco": ("Costco’s cheapest lunch", "Why is the combo still $1.50?"),
    "OpenAI": ("ChatGPT vs TikTok", "Who reached 100M first?"),
}


def opening(canvas, lead, clock, total_frames, variant="a"):
    if lead == "Amazon":
        elapsed = min((total_frames-1)/FPS,clock)
        canvas.text("Amazon sales since play" if variant=="a" else "How much before you scroll?",
                    .12,.22,85,lines=2)
        canvas.text(_cash(AMZN_SALES["rate"]*elapsed), .255,.444,235,canvas.accent)
        canvas.text(f"{elapsed:05.2f} s  ·  estimated sales", .461,.518,62)
        canvas.evidence("AMAZON FY2025 FORM 10-K","Annual net sales ÷ seconds in 2025")
        return
    if lead == "Ferrari":
        canvas.text("One Ferrari" if variant=="a" else "How many Toyotas match it?", .112,.217,100,lines=2)
        canvas.car(canvas.left,canvas.stage.y(.25),min(canvas.right-canvas.left,canvas.stage.s(570)),canvas.accent)
        canvas.text("How many Toyotas match it?" if variant=="a" else "One Ferrari sets the scale",
                    .42,.533,78,lines=2)
        canvas.evidence("2025 GROUP FILINGS","Estimated operating profit per vehicle")
        return
    stat, title, subtitle = OPENERS[lead]
    if variant=="b":
        title, question = ALT_QUESTIONS[lead]
        canvas.text(title,.124,.244,101,lines=2)
        canvas.line(.265)
        canvas.text(stat,.292,.462,196,canvas.accent,center=True)
        canvas.text(question,.482,.585,64,center=True,lines=2)
        canvas.text(subtitle,.600,.639,37,QUIET,center=True)
    else:
        canvas.text(title,.111,.211,88,lines=2)
        canvas.text(stat,.247,.440,230,canvas.accent)
        canvas.text(subtitle,.468,.566,64,lines=2)


def payoff(canvas, lead, clock, cue):
    revealed = round(clock*FPS) >= cue
    if lead == "Amazon":
        canvas.text("In the same 35 seconds",.11,.198,82,lines=2)
        if revealed:
            sales,income = AMZN_35["values"]
            canvas.bars((("Net sales",sales,_cash(sales)),("Net income",income,_cash(income))))
        canvas.evidence("AMAZON FY2025 FORM 10-K","Sales and profit are annual-average estimates")
    elif lead == "Ferrari":
        ferrari,toyota = AUTO_PROFIT["values"]
        ratio = round(ferrari/toyota)
        canvas.text(f"1 Ferrari ≈ {ratio} Toyotas" if revealed else "One Ferrari",.105,.202,91,lines=2)
        canvas.car(canvas.left,canvas.stage.y(.224),canvas.stage.s(104),canvas.accent)
        if revealed:
            step=(canvas.right-canvas.left)/17
            for n in range(ratio):
                canvas.car(canvas.left+(n%17)*step,canvas.stage.y(.298+(n//17)*.046),step*.82,"#A4B8D1")
            canvas.text(f"≈ {_cash(ferrari,'€')} vs {_cash(toyota,'€')}", .435,.529,70)
        canvas.evidence("FERRARI / TOYOTA FILINGS · 2025","Group operating profit ÷ units · ECB currency conversion")
    elif lead == "Nvidia":
        canvas.text("Ten years later",.11,.205,98)
        if revealed:
            nvidia,index = (round(row[-1]) for row in NVDA_WEALTH["series"])
            canvas.bars((("Nvidia",nvidia,"≈ "+_cash(round(nvidia,-3))),("Nasdaq-100",index,"≈ "+_cash(index))))
        canvas.evidence("NVIDIA FY2021 + FY2026 FILINGS","Jan 2016–Jan 2026 · dividends reinvested, before fees and taxes")
    elif lead == "OpenAI":
        canvas.text("Time to 100M users",.108,.193,82)
        if revealed:
            canvas.bars(tuple((name,value,f"{value:g} months") for name,value in
                              zip(AI_RACE["labels"],AI_RACE["values"],strict=True)),start=.199,step=.115)
        canvas.evidence("UBS / SIMILARWEB + SENSOR TOWER · 2023","Reported estimates · launch and measurement differ")
    else:
        if lead == "Starbucks":
            title, stat = "Operating income", f"${SBUX_RECEIPT['values'][-1]:.2f}"
            qualifier, source, method = "Per $100 of company revenue", "STARBUCKS FY2025 RESULTS", "Operating income, before tax"
        else:
            title, stat = "Membership fee revenue", f"${FEES['values'][0]:.3f}B"
            qualifier, source, method = f"Separate from the ${DOG['values'][0]:.2f} combo", "COSTCO FY2025 ANNUAL REPORT", "Per-combo profit is undisclosed"
        canvas.text(title,.11,.211,89,lines=2)
        if revealed:
            canvas.text(stat,.238,.438,222,canvas.accent)
            canvas.text(qualifier,.449,.528,61,lines=2)
        canvas.evidence(source,method)

"""Reviewed Week 2 stories, quantitative inputs, and three-word opening copy."""
from .launch_pack import LaunchStory, finale, receipt, scale

SECONDS = 365 * 24 * 60 * 60
APPLE_LAUNCH = "https://www.apple.com/newsroom/2007/06/28iPhone-Premieres-This-Friday-Night-at-Apple-Retail-Stores/"
MSFT_REPORTS = (
    "https://www.microsoft.com/investor/reports/ar12/financial-review/index.html",
    "https://www.microsoft.com/investor/reports/ar17/",
    "https://www.microsoft.com/investor/reports/ar22/index.html",
    "https://www.microsoft.com/investor/reports/ar25/index.html",
)
NFLX_FILINGS = (
    "https://about.netflix.com/en/news/made-in-asia-watched-by-the-world",
    "https://www.sec.gov/Archives/edgar/data/897878/000089787810000009/fwp-ps050.htm",
    "https://www.sec.gov/Archives/edgar/data/19617/000089109214009347/e61887fwp.htm",
)


def _chain(*periods):
    values = [1000]
    for period in periods:
        base = values[-1]
        values.extend(base * number / 100 for number in period)
    return values


MSFT = _chain((94.69, 83.82, 82.69, 95.69, 115.66),
              (116.38, 144.62, 157.17, 187.22, 258.45),
              (145.84, 201.36, 309.69, 416.25, 397.90),
              tuple(100 * value / 128.48 for value in (172.01, 227.51, 255.13)))
SP500 = _chain((86.88, 64.10, 73.35, 95.87, 101.09),
               (120.60, 150.27, 161.43, 167.87, 197.92),
               (114.37, 126.29, 135.77, 191.15, 170.86),
               tuple(100 * value / 125.85 for value in (150.51, 187.47, 215.89)))
NFLX = [1000 * value / 26.62 for value in (26.62, 29.89, 55.14, 175.70, 69.29, 92.78)]


def _clock(title, brands, rate, note):
    return dict(title=title, brands=brands, rate=rate, source_note=note)


def _wealth(title, brands, labels, years, series, pins, indices, note):
    return dict(title=title, brands=brands, labels=labels, years=list(years), series=series,
                pins=pins, pin_indices=indices, source_note=note)


MCD = ["McDonald's"]
MCD_NOTE = "2024 launch offer · participating US locations"
MEAL = scale("Four items, one bundle", MCD, ["Sandwiches", "Nuggets", "Sides + drinks"],
             [1, 4, 2], " items", MCD_NOTE)
MS_NOTE = "Microsoft annual reports · dividends reinvested"
MS = ["Microsoft", "Apple"]
MS_CHART = _wealth("$1,000 at the iPhone launch", MS, ["Microsoft", "S&P 500"], range(2007, 2026),
                   [MSFT, SP500], ["Early slump", "2022 dip", "June 2025"], [3, 15, 18], MS_NOTE)
MS_END = scale("June 2025 value", MS, ["Microsoft", "S&P 500"], [MSFT[-1], SP500[-1]], "$", MS_NOTE)
VISA = ["Visa"]
VISA_NOTE = "Visa FY2025 10-K · annual average"
VISA_RATE = 40_000_000_000 / SECONDS
AI = ["OpenAI"]
AI_NOTE = "OpenAI · July 2025 global usage · average"
AI_SCALE = scale("Messages in one second", AI, ["US reported floor", "Global reported floor"],
                 [330_000_000 / 86400, 2_500_000_000 / 86400], " msgs", AI_NOTE)
SP = ["Spotify"]
SP_NOTE = "Spotify FY2025 20-F · Premium segment"
SP_RECEIPT = receipt("Per $100 of Premium revenue", "Spotify", ["Cost of revenue", "Gross profit"],
                     [round(100 * 10184 / 15350, 2), round(100 * 5166 / 15350, 2)], SP_NOTE)
NET = ["Netflix"]
NET_NOTE = "Dec. 2007–Dec. 2012 · closing prices"
NET_CHART = _wealth("The streaming bet", NET, ["Netflix", "Starting cash"], range(2007, 2013),
                    [NFLX, [1000] * 6], ["2007 starting point", "2011 drop", "2012 recovery"],
                    [0, 4, 5], NET_NOTE)
NET_END = scale("December 2012 value", NET, ["Starting cash", "Netflix"], [1000, NFLX[-1]], "$", NET_NOTE)
WAL = ["Walmart"]
WAL_NOTE = "Walmart FY2026 · annual revenue / seconds"
WAL_RATE = 713_200_000_000 / SECONDS
WAL_SCALES = scale("At the same average pace", WAL, ["1 second", "10 seconds", "35 seconds"],
                   [WAL_RATE, WAL_RATE * 10, WAL_RATE * 35], "$", WAL_NOTE)

WEEK_TWO = (
    LaunchStory("What You Really Pay for in a $5 McDonald's Meal",
                "What Did McDonald’s Put in a $5 Meal?", tuple(MCD),
                "At launch in June 2024, participating US restaurants offered a McDouble or McChicken, small fries, four McNuggets, and a small soft drink for $5. The price was for a limited-time bundle. Item costs and franchise profit on that order were not disclosed.",
                ("https://corporate.mcdonalds.com/corpmcd/our-stories/article/mcdonalds-kicks-off-summer-ofvalue-across-the-us.html",), (
                    ("finale", "What did five dollars really buy at McDonald's?", finale("$5 Meal Deal", "June 2024 launch", MCD)),
                    ("finale", "Start with the sandwich, because you had two choices.", finale("Pick a sandwich", "McDouble or McChicken", MCD)),
                    ("scale_shock", "Then came four nuggets, small fries, and a drink.", MEAL),
                    ("finale", "The deal launched across participating U S locations that summer.", finale("US launch offer", "Participating stores", MCD)),
                    ("finale", "That was the price for the whole tray together.", finale("$5 together", "Four menu items", MCD)),
                    ("finale", "We don't know what each item cost the restaurant.", finale("Costs undisclosed", "No itemized food costs", MCD)),
                    ("scale_shock", "The trick was bundling four menu items into one order.", MEAL),
                    ("finale", "Now picture that tray and ask the obvious question.", finale("One tray", "$5 at launch", MCD)),
                )),
    LaunchStory("What $1,000 in Microsoft at the iPhone Launch Would Be Worth",
                "$1,000 in Microsoft at the iPhone Launch?", tuple(MS),
                f"Microsoft’s total-return tables model $1,000 at June 2007 month-end, when the original iPhone went on sale, as approximately ${MSFT[-1]:,.0f} by June 2025 vs. ${SP500[-1]:,.0f} for the S&P 500. Chained company-reported indexes include dividends reinvested and exclude trading costs or taxes. The endpoint is historical.",
                (APPLE_LAUNCH, *MSFT_REPORTS), (
                    ("wealth_race", "What if you bought Microsoft when the iPhone arrived?", MS_CHART),
                    ("finale", "It's June, and shoppers are lining up for Apple.", finale("June 2007", "Original iPhone goes on sale", MS)),
                    ("wealth_race", "We put a thousand dollars into Microsoft stock instead.", MS_CHART),
                    ("wealth_race", "Three years in, that position was under water.", MS_CHART),
                    ("wealth_race", "But the later climb makes that early dip look small.", MS_CHART),
                    ("scale_shock", "By June twenty twenty five, it's about twenty four grand.", MS_END),
                    ("scale_shock", "That's with dividends reinvested, and well ahead of the index.", MS_END),
                    ("finale", "It all started with one choice at that launch.", finale("$1,000 starting point", "June 2007 through June 2025", MS)),
                )),
    LaunchStory("How Much Visa Makes in the Time It Takes You to Tap",
                "The $1,268 Second Behind a Visa Tap", tuple(VISA),
                "Visa reported $40.0 billion net revenue and 257.545 billion Visa-processed transactions in FY2025, equivalent to about $1,268 and 8,167 processed transactions per second. Dividing net revenue by processed transactions gives an illustrative 15.5 cents. That ratio includes other revenue and cannot tell you the fee on a specific purchase.",
                ("https://www.sec.gov/Archives/edgar/data/1403161/000140316125000089/v-20250930.htm",), (
                    ("live_counter", "What does Visa earn in the time you tap?", _clock("Visa revenue since play", VISA, VISA_RATE, VISA_NOTE)),
                    ("finale", "That beep is one transaction in a worldwide network.", finale("One tap", "Visa’s worldwide network", VISA)),
                    ("finale", "Visa reported forty billion dollars in annual net revenue.", finale("$40.0 billion", "FY2025 net revenue", VISA)),
                    ("live_counter", "Spread across the year, that's twelve hundred dollars a second.", _clock("Visa revenue since play", VISA, VISA_RATE, VISA_NOTE)),
                    ("finale", "Its network processed over eight thousand transactions per second.", finale("~8,167 per second", "Visa-processed transactions", VISA)),
                    ("finale", "Divide those totals and you get roughly sixteen cents.", finale("~15.5¢ per transaction", "Annual totals divided", VISA)),
                    ("finale", "That's an average across the business, including other revenue.", finale("Revenue ratio", "Actual checkout fees vary", VISA)),
                    ("live_counter", "You can see the scale in just one tap.", _clock("Visa revenue since play", VISA, VISA_RATE, VISA_NOTE)),
                )),
    LaunchStory("How Many ChatGPT Prompts Could One AI Data Center Handle?",
                "ChatGPT’s 29,000-a-Second Traffic Rush", tuple(AI),
                "OpenAI reported over 2.5 billion ChatGPT messages worldwide and over 330 million in the US per day in July 2025. Those are roughly 29,000 and 3,800 per second averaged over a day. OpenAI did not break out a single data center’s capacity in this report. Server imagery is illustrative.",
                ("https://openai.com/global-affairs/new-economic-analysis/",
                 "https://cdn.openai.com/pdf/a253471f-8260-40c6-a2cc-aa93fe9f142e/economic-research-chatgpt-usage-paper.pdf"), (
                    ("scale_shock", "How many ChatGPT messages hit send every single second?", AI_SCALE),
                    ("finale", "One prompt feels tiny when you're staring at your screen.", finale("One message", "Now zoom out", AI)),
                    ("finale", "OpenAI counted more than two billion messages a day.", finale(">2.5 billion per day", "Worldwide · July 2025", AI)),
                    ("scale_shock", "Spread that out, and it's about twenty nine thousand a second.", AI_SCALE),
                    ("finale", "That includes over three hundred million daily U S messages.", finale(">330 million per day", "United States · July 2025", AI)),
                    ("finale", "Those are users worldwide, spread across the whole service.", finale("Global traffic", "Worldwide · July 2025", AI)),
                    ("finale", "The report doesn't break out what one site handles.", finale("One site?", "Capacity undisclosed", AI)),
                    ("finale", "Next time you hit send, think about that second.", finale("One second", "~29,000 global messages", AI)),
                )),
    LaunchStory("Where Your $100 Spotify Subscription Spending Goes",
                "Where Does $100 of Spotify Premium Go?", tuple(SP),
                "Spotify’s FY2025 Premium segment reported €15.350B revenue, €10.184B cost of revenue, and €5.166B gross profit. Applied proportionately to $100 of segment revenue, that’s $66.35 cost of revenue and $33.65 gross profit before operating expenses. Cost of revenue includes royalties and other costs. It is not an individual subscription statement or an artist-specific payout.",
                ("https://www.sec.gov/Archives/edgar/data/1639920/000162828026006874/ck0001639920-20251231.htm",), (
                    ("cost_breakdown", "Where does a hundred dollars of Spotify Premium go?", SP_RECEIPT),
                    ("finale", "Open the accounts and look at the Premium business.", finale("Premium segment", "Spotify · FY2025", SP)),
                    ("cost_breakdown", "About sixty six dollars goes to cost of revenue.", SP_RECEIPT),
                    ("finale", "Royalties are in there, alongside other costs of delivery.", finale("Royalties + other costs", "Inside cost of revenue", SP)),
                    ("cost_breakdown", "That leaves almost thirty four dollars in gross profit.", SP_RECEIPT),
                    ("finale", "From there, Spotify still has operating expenses to pay.", finale("Gross profit", "Before operating expenses", SP)),
                    ("finale", "It's the whole Premium business scaled to a hundred.", finale("Segment-level ratio", "FY2025 Premium revenue", SP)),
                    ("cost_breakdown", "And that's the breakdown hiding behind your play button.", SP_RECEIPT),
                )),
    LaunchStory("If You Put $1,000 Into Netflix When Streaming Launched",
                "$1,000 in Netflix in 2007: What Happened?", tuple(NET),
                "Netflix introduced streaming during 2007. This example begins at the December 2007 close, not the release day. Using comparable pre-2015-split historical closes ($26.62 at entry and $92.78 at December 2012), $1,000 became approximately $3,485 before fees and taxes. The chart plots year-end snapshots against the original cash amount.",
                NFLX_FILINGS, (
                    ("wealth_race", "What if you bought Netflix when streaming was new?", NET_CHART),
                    ("finale", "The company was still mailing discs when streaming arrived.", finale("Streaming starts", "Netflix · 2007", NET)),
                    ("wealth_race", "Put a thousand dollars in at that year's close.", NET_CHART),
                    ("wealth_race", "Three years later, the stake is worth over six grand.", NET_CHART),
                    ("wealth_race", "Then it tumbles, giving back most of the surge.", NET_CHART),
                    ("scale_shock", "By the end of twenty twelve, you're near thirty five hundred.", NET_END),
                    ("scale_shock", "You more than tripled your money, despite that crash.", NET_END),
                    ("finale", "So go back to when discs still came by mail.", finale("December closes", "2007 through 2012", NET)),
                )),
    LaunchStory("How Much Money Walmart Rings Up Before You Finish This Short",
                "Walmart Rings Up $791,000 in 35 Seconds?", tuple(WAL),
                "Walmart reported $713.2 billion in FY2026 total revenue. Spread evenly across 365 days, that is about $22,615 per second or $791,540 in 35 seconds. Total revenue includes membership and other income and is not a live tally of register activity.",
                ("https://corporate.walmart.com/news/2026/04/23/walmart-releases-2026-annual-report-and-proxy-statement",
                 "https://corporate.walmart.com/content/dam/corporate/documents/newsroom/2026/02/19/walmart-releases-q4-fy26-earnings/q4-fy26-earnings-release.pdf"), (
                    ("live_counter", "How much revenue does Walmart bring in while you watch?", _clock("Walmart revenue since play", WAL, WAL_RATE, WAL_NOTE)),
                    ("finale", "Start with over seven hundred billion dollars in revenue.", finale("$713.2 billion", "Walmart FY2026 total revenue", WAL)),
                    ("live_counter", "Spread it across the year and watch the clock.", _clock("Walmart revenue since play", WAL, WAL_RATE, WAL_NOTE)),
                    ("scale_shock", "One second alone comes out above twenty two thousand dollars.", WAL_SCALES),
                    ("scale_shock", "Ten seconds gets you past two hundred thousand dollars.", WAL_SCALES),
                    ("finale", "This includes membership income along with what Walmart sells.", finale("Total revenue", "Includes membership and other income", WAL)),
                    ("scale_shock", "In thirty five seconds, you're closing in on eight hundred grand.", WAL_SCALES),
                    ("live_counter", "That's the annual average, and the clock starts again.", _clock("Walmart revenue since play", WAL, WAL_RATE, WAL_NOTE)),
                ), minimum_seconds=35),
)

_HOOKS = (
    "$5 BUYS WHAT?", "$1,000 BECAME WHAT?", "EVERY TAP COUNTS", "BILLIONS OF PROMPTS",
    "WHERE $100 GOES", "STREAMING CHANGED EVERYTHING", "WATCH WALMART SELL",
)
_STORIES = {story.topic.casefold(): story for story in WEEK_TWO}
_OPENERS = dict(zip(_STORIES, _HOOKS, strict=True))


def get_week_two(topic: str) -> LaunchStory | None:
    return _STORIES.get(topic.casefold())


def photo_hook_text(topic: str, spoken: str) -> str:
    return _OPENERS.get(topic.casefold()) or " ".join(spoken.upper().split()[:3])

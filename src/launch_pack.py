"""Reviewed figures, sources and story beats for the November launch."""
from dataclasses import dataclass
from datetime import date

START = date(2026, 11, 26)


@dataclass(frozen=True)
class LaunchStory:
    topic: str
    title: str
    brands: tuple[str, ...]
    summary: str
    sources: tuple[str, ...]
    beats: tuple[tuple[str, str, dict], ...]
    minimum_seconds: float = 0


def receipt(title, brand, labels, values, note):
    return dict(title=title, brands=[brand], labels=labels, values=values, unit="$", source_note=note)


def scale(title, brands, labels, values, unit, note):
    return dict(title=title, brands=brands, labels=labels, values=values, unit=unit, source_note=note)


def finale(title, subtitle, brands):
    return dict(title=title, subtitle=subtitle, brands=brands)


APPLE = ["Apple"]
APPLE_NOTE = "Apple launch price / TD Cowen teardown estimate, 2024"
APPLE_RECEIPT = receipt("The iPhone receipt", "Apple", ["Estimated build", "Remaining before other costs"],
                       [485, 714], APPLE_NOTE)
NVDA = ["Nvidia", "Apple"]
NVDA_NOTE = "Nvidia FY2021 and FY2026 filings · dividends reinvested"
NVDA_WEALTH = dict(title="What $1,000 became", brands=NVDA, labels=["Nvidia", "Nasdaq-100"],
                   years=list(range(2016, 2027)),
                   series=[[1000, 3852.4, 8419.3, 5556.7, 8724.9, 18129.1,
                            *(round(18129.1 * index) for index in (1.7598, 1.5705, 4.7088, 11.0068, 14.4875))],
                           [1000, 1211.3, 1663.8, 1671.4, 2199.5, 3189.3,
                            *(round(3189.3 * index) for index in (1.1260, .9560, 1.3807, 1.7395, 2.0601))]],
                   pins=["2019 pullback", "2023 dip", "2026 finish"], pin_indices=[3, 7, 10],
                   source_note=NVDA_NOTE)
AMZN = ["Amazon"]
AMZN_NOTE = "Amazon FY2025 10-K · annual averages"
SECONDS = 365 * 24 * 60 * 60
SALES, INCOME = 716_924_000_000, 77_670_000_000
AMZN_SALES = dict(title="Amazon sales since play", brands=AMZN, rate=SALES / SECONDS, source_note=AMZN_NOTE)
AMZN_INCOME = dict(title="Amazon profit since play", brands=AMZN, rate=INCOME / SECONDS, source_note=AMZN_NOTE)
AMZN_35 = scale("In thirty-five seconds", AMZN, ["Net sales", "Net income"],
                [SALES * 35 / SECONDS, INCOME * 35 / SECONDS], "$", AMZN_NOTE)
SBUX = ["Starbucks"]
SBUX_NOTE = "Starbucks FY2025 · company-wide per $100 of revenue"
SBUX_RECEIPT = receipt("Where the $100 goes", "Starbucks",
                       ["Products and distribution", "Store operations", "Other operating costs", "Operating income"],
                       [31.4, 45.9, 14.8, 7.9], SBUX_NOTE)
COST = ["Costco"]
COST_NOTE = "Costco FY2025 annual report · U.S. combo price"
FEES = scale("The membership engine", COST, ["Membership fees", "Company net income"],
             [5.323, 8.099], "$B", COST_NOTE)
DOG = scale("That famous combo", COST, ["Hot dog and drink", "Gold Star annual fee"], [1.5, 65], "$", COST_NOTE)
AUTO = ["Ferrari", "Toyota"]
AUTO_NOTE = "Group operating profit ÷ units · FY2025 · ECB € conversion"
AUTO_PROFIT = scale("Operating profit per vehicle", AUTO, AUTO, [154692, 3030], "€", AUTO_NOTE)
AUTO_UNITS = scale("The volume trade-off", AUTO, AUTO, [13640, 9362000], "vehicles",
                   "Ferrari CY2025 shipments / Toyota FY2025 consolidated sales")
AI = ["OpenAI", "TikTok", "Instagram"]
AI_NOTE = "UBS / Similarweb and Sensor Tower estimates, via Reuters (2023)"
AI_RACE = scale("Race to 100 million", AI, ["ChatGPT", "TikTok", "Instagram"], [2, 9, 30], "months", AI_NOTE)


STORIES = (
    LaunchStory(
        "How Apple Makes $700 Profit on One $1,200 iPhone",
        "Apple’s $1,199 iPhone: Is $714 Really Profit?", tuple(APPLE),
        "A $485 teardown estimate leaves a $714 retail-to-build gap. Apple does not disclose net profit per device.",
        ("https://www.apple.com/newsroom/2024/09/apple-debuts-iphone-16-pro-and-iphone-16-pro-max/",
         "https://appleinsider.com/articles/24/10/01/iphone-16-models-cost-a-little-more-to-make-than-the-iphone-15/"),
        (("cost_breakdown", "Does Apple pocket seven hundred dollars from your iPhone?", APPLE_RECEIPT),
         ("finale", "Start with the price Apple put on its Pro Max.", finale("$1,199 at launch", "IPHONE 16 PRO MAX", APPLE)),
         ("cost_breakdown", "A teardown put parts, packaging, and assembly below five hundred.", APPLE_RECEIPT),
         ("scale_shock", "Subtract that estimate and the leftover looks like pure profit.",
          scale("Price versus build", APPLE, ["Launch price", "Estimated build"], [1199, 485], "$", APPLE_NOTE)),
         ("finale", "But building the phone is only part of the bill.", finale("The missing costs", "R&D · MARKETING · OTHER COSTS", APPLE)),
         ("cost_breakdown", "That leftover still has to cover things like marketing.", APPLE_RECEIPT),
         ("finale", "Apple never tells us exactly what this model earns.", finale("Per-device profit", "UNDISCLOSED BY APPLE", APPLE)),
         ("cost_breakdown", "Seven hundred is the gap, before Apple's other costs.", APPLE_RECEIPT)),
    ),
    LaunchStory(
        "If You Invested $1,000 in Nvidia Instead of Buying an iPhone in 2016",
        "The $1,000 Nvidia Bet vs a 2016 iPhone", tuple(NVDA),
        "A hypothetical January 2016 Nvidia investment grew to about $263,000 by January 2026, using Nvidia’s total-return tables. The Nasdaq-100 benchmark reached about $6,570 before fees and taxes.",
        ("https://www.sec.gov/Archives/edgar/data/1045810/000104581021000010/nvda-20210131.htm",
         "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000038/a2026-annualxreportxwebxfi.pdf",
         "https://www.apple.com/newsroom/2016/09/apple-introduces-iphone-7-iphone-7-plus.html"),
        (("wealth_race", "What if your iPhone money went into Nvidia instead?", {**NVDA_WEALTH, "reveal_until": 0.20}),
         ("finale", "Back in twenty sixteen, Apple launched the iPhone Seven.", finale("A phone or a stock?", "THE $1,000 THOUGHT EXPERIMENT", NVDA)),
         ("wealth_race", "Picture putting a thousand dollars into Nvidia that January.", {**NVDA_WEALTH, "reveal_until": 0.50}),
         ("scale_shock", "The catch? You would've watched that investment fall hard.",
          scale("The first big dip", NVDA[:1], ["Jan. 2018", "Jan. 2019"], [8419.3, 5556.7], "$", NVDA_NOTE)),
         ("wealth_race", "The portfolio recovered, then hit another dip before the boom.", {**NVDA_WEALTH, "reveal_until": 0.80}),
         ("finale", "This assumes you reinvested dividends and never sold shares.", finale("Dividends reinvested", "HISTORICAL · BEFORE FEES AND TAXES", NVDA)),
         ("wealth_race", "Ten years later, that grand became roughly two hundred sixty thousand.", NVDA_WEALTH),
         ("finale", "That was one extraordinary stock, with real drops along the way.", finale("About $263,000", "JANUARY 2016 → JANUARY 2026", NVDA))),
    ),
    LaunchStory(
        "How Much Money Amazon Makes While You Watch This 35-Second Short",
        "Amazon’s $796,000 in 35 Seconds, Explained", tuple(AMZN),
        "Amazon’s $716.924 billion FY2025 net sales and $77.670 billion net income imply about $796,000 and $86,000 per 35 seconds. The animation models annual averages.",
        ("https://www.sec.gov/Archives/edgar/data/1018724/000101872426000004/amzn-20251231.htm",),
        (("live_counter", "How much will Amazon sell before this video ends?", AMZN_SALES),
         ("finale", "The clock uses Amazon's actual sales from twenty twenty five.", finale("$716.9 billion", "FY2025 NET SALES", AMZN)),
         ("live_counter", "Spread that across the year and watch the dollars climb.", AMZN_SALES),
         ("scale_shock", "But that giant sales number isn't what Amazon keeps.", AMZN_35),
         ("live_counter", "Now switch the clock from sales to net income.", AMZN_INCOME),
         ("finale", "It's a yearly average, so real sales spike and dip.", finale("An average, not a feed", "ANNUAL TOTAL ÷ SECONDS IN 2025", AMZN)),
         ("scale_shock", "At thirty five seconds, revenue is nearly eight hundred thousand.", AMZN_35),
         ("live_counter", "The profit clock tells a much smaller story instead.", AMZN_INCOME)),
        minimum_seconds=35,
    ),
    LaunchStory(
        "Where Every $100 You Spend at Starbucks Actually Goes",
        "Where Starbucks Puts Every $100 It Makes", tuple(SBUX),
        "For every $100 of FY2025 Starbucks revenue, about $46 went to store operations, $31 to product and distribution, $15 to other operating costs, and $8 was operating income.",
        ("https://investor.starbucks.com/news/financial-releases/news-details/2025/Starbucks-Reports-Q4-and-Full-Fiscal-Year-2025-Results/default.aspx",),
        (("cost_breakdown", "Where does your money go after you buy Starbucks?", SBUX_RECEIPT),
         ("finale", "Start with a hundred dollars from across the business.", finale("Every $100 of sales", "FY2025 · COMPANY-WIDE", SBUX)),
         ("cost_breakdown", "Nearly half went to running stores, including staff and rent.", SBUX_RECEIPT),
         ("scale_shock", "Products and distribution took another thirty one dollars or so.",
          scale("The biggest costs", SBUX, ["Store operations", "Products and distribution"], [45.9, 31.4], "$", SBUX_NOTE)),
         ("cost_breakdown", "Then other operating expenses took about fifteen dollars more.", SBUX_RECEIPT),
         ("finale", "That leaves about eight dollars of operating income, before taxes.", finale("About $8", "OPERATING INCOME PER $100", SBUX)),
         ("cost_breakdown", "These are corporate averages across stores, products, and licenses.", SBUX_RECEIPT),
         ("finale", "Turns out serving the coffee costs more than supplying it.", finale("$46 runs the stores", "THE BIGGEST LINE ON THE RECEIPT", SBUX))),
    ),
    LaunchStory(
        "Why Costco Loses Money on $1.50 Hot Dogs to Make Billions",
        "Costco’s $1.50 Hot Dog and Its $5B Business", tuple(COST),
        "The $1.50 U.S. combo anchors Costco’s value pitch. Unit profitability is undisclosed. FY2025 membership fee revenue was $5.323 billion.",
        ("https://www.sec.gov/Archives/edgar/data/909832/000090983225000157/costannualreport2025.pdf",
         "https://www.axios.com/2026/05/02/costco-hot-dog-combo-options-water"),
        (("scale_shock", "How does Costco still sell lunch for a buck fifty?", DOG),
         ("finale", "The famous combo gets you a hot dog and drink.", finale("$1.50 for both", "U.S. FOOD COURT COMBO", COST)),
         ("scale_shock", "A cheap lunch is an easy reason to come back.", DOG),
         ("finale", "But Costco doesn't publish what it makes per combo.", finale("Combo profit", "UNIT ECONOMICS UNDISCLOSED", COST)),
         ("bar_race", "The big number it does publish is membership fees.", FEES),
         ("finale", "Those fees topped five billion dollars in one year.", finale("$5.323 billion", "FY2025 MEMBERSHIP FEE REVENUE", COST)),
         ("scale_shock", "That's membership revenue, while net income covers the whole business.", FEES),
         ("finale", "The hot dog sells lunch and makes membership feel valuable.", finale("Lunch is the hook", "MEMBERSHIP FEES RECUR", COST))),
    ),
    LaunchStory(
        "How Much Profit Ferrari Makes Per Car vs Toyota",
        "Ferrari vs Toyota: A 51× Profit-per-Car Gap?", tuple(AUTO),
        "Reported group operating profit divided by units comes to about €155,000 for Ferrari and €3,030 for Toyota. Fiscal periods differ. This is a group-level ratio, including other business lines.",
        ("https://www.sec.gov/Archives/edgar/data/1648416/000164841626000018/fnvfy2025results.htm",
         "https://global.toyota/pages/global_toyota/ir/financial-results/2025_4q_summary_en.pdf",
         "https://data.ecb.europa.eu/data/datasets/EXR/EXR.A.JPY.EUR.SP00.A"),
        (("scale_shock", "How many Toyotas match the profit behind one Ferrari?", AUTO_PROFIT),
         ("finale", "First, split each group's operating profit across its vehicle sales.", finale("Profit divided by units", "GROUP-LEVEL ESTIMATES", AUTO)),
         ("bar_race", "Toyota moves millions of vehicles while Ferrari ships thousands.", AUTO_UNITS),
         ("scale_shock", "But per vehicle, the profit comparison flips the picture.", AUTO_PROFIT),
         ("finale", "Ferrari comes out near one hundred fifty five thousand euros.", finale("About €155,000", "FERRARI GROUP PROFIT ÷ SHIPMENTS", AUTO)),
         ("scale_shock", "Toyota comes out near three thousand, after converting from yen.", AUTO_PROFIT),
         ("finale", "Company profits include other businesses, and reporting periods differ.", finale("Two group ratios", "OTHER BUSINESS LINES INCLUDED", AUTO)),
         ("scale_shock", "It's roughly fifty times more operating profit per vehicle.", AUTO_PROFIT)),
    ),
    LaunchStory(
        "How OpenAI Reached 100 Million Users Faster Than TikTok and Instagram",
        "ChatGPT’s 2-Month Race to 100 Million Users", tuple(AI),
        "UBS estimated ChatGPT reached 100 million monthly users in about two months. Reuters reported comparisons of about nine months for TikTok and 30 for Instagram, with differing measurement and launch conventions.",
        ("https://www.similarweb.com/blog/insights/ai-news/chatgpt-birthday/",
         "https://www.investing.com/news/economy/chatgpt-sets-record-for-fastestgrowing-user-base--analyst-note-2993773",
         "https://openai.com/index/chatgpt/"),
        (("scale_shock", "How did ChatGPT outrun TikTok without a video feed?", AI_RACE),
         ("finale", "OpenAI put a chatbot on the web for anyone.", finale("November 2022", "CHATGPT RESEARCH PREVIEW", AI)),
         ("scale_shock", "An analyst estimated a hundred million monthly users by January.", AI_RACE),
         ("finale", "The comparison put TikTok around nine months after global launch.", finale("About 9 months", "TIKTOK ESTIMATE · GLOBAL LAUNCH", ["TikTok"])),
         ("scale_shock", "Instagram had taken about two and a half years.", AI_RACE),
         ("finale", "Using ChatGPT was as simple as typing a question.", finale("Start with a question", "A CHATBOX ON THE WEB", ["OpenAI"])),
         ("scale_shock", "Different estimates and launch dates make this comparison approximate.", AI_RACE),
         ("finale", "Still, the standout number is two months to that milestone.", finale("About 2 months", "CHATGPT · UBS ESTIMATE", AI))),
    ),
)

_BY_TOPIC = {" ".join(story.topic.casefold().split()): story for story in STORIES}


def get_story(topic: str) -> LaunchStory | None:
    return _BY_TOPIC.get(" ".join(topic.casefold().split()))

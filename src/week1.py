"""Dated comparison snapshots for the Week 1 editorial plan."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    title: str
    left: float
    right: float
    unit: str
    source: str
    narration: str


@dataclass(frozen=True)
class Battle:
    left: str
    right: str
    subtitle: str
    hook: str
    scope: str
    between: tuple[str, str]
    caveat: str
    ending: str
    snapshots: tuple[Snapshot, Snapshot, Snapshot]
    source_urls: tuple[str, ...]


WEEK_ONE = {
    "nvidia vs apple market cap race 2016 to 2026": Battle(
        "Nvidia", "Apple", "THE 10-YEAR RACE", "How did Nvidia close a tenfold gap with Apple?",
        "These are dated market caps, in US dollars.",
        ("At first, Apple was more than ten times bigger.", "Then the ranking changed in just one more year."),
        "Those March prices capture a single day in the race.",
        "Nvidia flipped a tenfold deficit into a March lead.",
        (Snapshot("YEAR-END 2016", 57.53, 608.96, "$B", "CompaniesMarketCap, 2016 year-end", "Apple started far ahead of the chip designer."),
         Snapshot("MARCH 2025", 2644, 3337, "$B", "PwC Global Top 100, March 31 2025", "By the next snapshot, Apple's relative lead had narrowed."),
         Snapshot("MARCH 2026", 4237, 3726, "$B", "PwC Global Top 100, March 31 2026", "One year later, Nvidia led by roughly five hundred billion.")),
        ("https://companiesmarketcap.com/nvidia/marketcap/", "https://companiesmarketcap.com/apple/marketcap/",
         "https://www.pwc.co.uk/audit/assets/pdf/global-100/companies/global-top-100-companies-2026.pdf"),
    ),
    "openai vs anthropic valuation explosion": Battle(
        "OpenAI", "Anthropic", "THE FUNDING RACE", "How fast did a fivefold valuation gap flip?",
        "Compare disclosed post-money funding valuations in US dollars.",
        ("OpenAI's March valuation was almost five times higher.", "Anthropic's next announced round nearly tripled its valuation."),
        "These deals closed on different dates, at different terms.",
        "By May, Anthropic's disclosed round exceeded OpenAI's March valuation.",
        (Snapshot("MARCH 2025 ROUNDS", 300, 61.5, "$B", "OpenAI and Anthropic funding announcements, March 2025", "OpenAI led by a wide margin in these rounds."),
         Snapshot("MAR / SEP 2025", 300, 183, "$B", "OpenAI March 2025 and Anthropic September 2025 funding announcements", "Anthropic narrowed the gap with its September round."),
         Snapshot("MAR / MAY 2026", 852, 965, "$B", "OpenAI March 31 and Anthropic May 28, 2026 rounds", "Anthropic moved ahead in the two spring funding rounds.")),
        ("https://openai.com/index/march-funding-updates/",
         "https://openai.com/index/accelerating-the-next-phase-ai/",
         "https://www.anthropic.com/news/anthropic-raises-series-e-at-usd61-5b-post-money-valuation",
         "https://www.anthropic.com/news/anthropic-raises-series-f-at-usd183b-post-money-valuation",
         "https://www.anthropic.com/news/series-h"),
    ),
    "netflix vs disney plus subscriber battle": Battle(
        "Netflix", "Disney+", "THE STREAMING GAP", "Who added more paid accounts across three snapshots?",
        "Compare reported paid accounts around December each year.",
        ("Both streaming services added paid subscribers across these snapshots.", "Netflix pulled ahead by an even wider margin here."),
        "Disney Plus excludes Hotstar, and reporting scope changed.",
        "Netflix crossed three hundred million in this final snapshot.",
        (Snapshot("DECEMBER 2022", 230.75, 104.3, "M", "Netflix Q4 2023 letter and Disney Q1 FY2023 call, December 2022", "Netflix already had more than double Disney Plus Core."),
         Snapshot("DECEMBER 2023", 260.28, 111.3, "M", "Netflix Q4 2023 letter and Disney Q1 FY2024 earnings", "A year later, both totals had moved higher."),
         Snapshot("DECEMBER 2024", 301.63, 124.6, "M", "Netflix Q4 2024 letter and Disney Q1 FY2025 earnings", "Netflix reached about three hundred and two million.")),
        ("https://ir.netflix.net/files/doc_financials/2023/q4/NEW-FINAL-Q4-23-Shareholder-Letter.pdf",
         "https://ir.netflix.net/investor-news-and-events/investor-events/event-details/2025/Netflix-Fourth-Quarter-2024-Earnings-Interview-2025-sZnTu2Hz5E/default.aspx",
         "https://thewaltdisneycompany.com/app/uploads/2023/01/q1-fy23-earnings-transcript.pdf",
         "https://investors.thewaltdisneycompany.com/news/news-details/2024/The-Walt-Disney-Company-Reports-First-Quarter-Earnings-for-Fiscal-2024-02-07-2024/default.aspx",
         "https://investors.thewaltdisneycompany.com/news/news-details/2025/The-Walt-Disney-Company-Reports-First-Quarter-Earnings-for-Fiscal-2025-02-05-2025/default.aspx"),
    ),
    "tesla vs byd global ev sales race": Battle(
        "Tesla", "BYD", "THE EV LEAD FLIPS", "How did a close EV race suddenly flip?",
        "Count battery electrics only, excluding plug-in hybrids.",
        ("BYD narrowed the gap sharply the following year.", "Then Tesla deliveries fell while BYD's sales rose."),
        "Tesla reports deliveries, while BYD reports passenger vehicle sales.",
        "BYD led by more than six hundred thousand in twenty twenty-five.",
        (Snapshot("2023 BATTERY EVS", 1809, 1575, "K", "Tesla and BYD annual delivery and sales reports, 2023", "Tesla led by roughly a quarter million vehicles."),
         Snapshot("2024 BATTERY EVS", 1789, 1765, "K", "Tesla and BYD annual delivery and sales reports, 2024", "The gap dropped to roughly twenty-four thousand."),
         Snapshot("2025 BATTERY EVS", 1636, 2257, "K", "Tesla and BYD annual delivery and sales reports, 2025", "In twenty twenty-five, BYD cleared two million.")),
        ("https://ir.tesla.com/_flysystem/s3/sec/000162828026003952/tsla-20251231-gen.pdf",
         "https://www.bydglobal.com/cn/en/BYD_ENInvestor/InvestorAnnals_mob.html",
         "https://makeyourchart.com/templates/ev-deliveries-tesla-byd"),
    ),
    "microsoft vs google cloud revenue war": Battle(
        "Microsoft", "Google", "CLOUD REVENUE", "Three years of cloud revenue. Who grew faster?",
        "Compare each company's disclosed cloud revenue, in billions.",
        ("Microsoft counts cloud software and Azure in its total.", "Google grew faster in percentage terms across these endpoints."),
        "The companies report different cloud bundles and fiscal year-ends.",
        "Google grew faster, while Microsoft added more dollars.",
        (Snapshot("2023 REPORTED CLOUD", 111.6, 33.088, "$B", "Microsoft FY2025 annual report and Alphabet 2025 10-K, 2023 series", "Microsoft's broader cloud total opened with a large lead."),
         Snapshot("2024 REPORTED CLOUD", 137.7, 43.229, "$B", "Microsoft FY2025 annual report and Alphabet 2025 10-K, 2024 series", "Both cloud figures climbed in the next reported year."),
         Snapshot("2025 REPORTED CLOUD", 168.9, 58.705, "$B", "Microsoft FY2025 annual report and Alphabet 2025 10-K, 2025 series", "Both posted their highest totals in this comparison.")),
        ("https://www.microsoft.com/investor/reports/ar25/index.html",
         "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/R90.htm"),
    ),
    "amazon vs walmart total revenue timeline": Battle(
        "Amazon", "Walmart", "THE REVENUE FLIP", "How did Amazon close a seventy-billion-dollar gap?",
        "Compare consolidated annual top lines across nearby reporting years.",
        ("Walmart started more than seventy billion dollars ahead.", "A year later, the gap was about forty-three billion."),
        "Walmart's fiscal year ends a month after Amazon's.",
        "In the last pair, Amazon led by under four billion.",
        (Snapshot("DEC 2023 / JAN 2024", 574.785, 648.125, "$B", "Amazon 2025 10-K and Walmart FY2026 10-K", "Walmart reported a sizeable lead in the first pair."),
         Snapshot("DEC 2024 / JAN 2025", 637.959, 680.985, "$B", "Amazon 2025 10-K and Walmart FY2026 10-K", "Amazon chipped away at that lead the next year."),
         Snapshot("DEC 2025 / JAN 2026", 716.924, 713.163, "$B", "Amazon 2025 10-K and Walmart FY2026 10-K", "The third pair shows Amazon slightly in front.")),
        ("https://www.sec.gov/Archives/edgar/data/1018724/000101872426000004/amzn-20251231.htm",
         "https://stock.walmart.com/sec-filings/all-sec-filings/content/0000104169-26-000055/wmt-20260131.htm"),
    ),
    "spacex vs nasa launch cost per kilogram": Battle(
        "Falcon 9", "SLS", "COST PER KILO", "What explains a roughly thirteenfold price-to-capacity gap?",
        "Divide published price or cost by maximum orbital payload.",
        ("One figure is a quote, the other a mission estimate.", "Maximum payload is a capability, not a booked payload."),
        "The NASA estimate includes Orion and ground operations.",
        "These ratios illustrate scope, not interchangeable launch prices.",
        (Snapshot("PRICE VS COST", 74, 4100, "$M", "SpaceX standard 2026 terms and NASA OIG 2021 SLS/Orion estimate", "Falcon's list price and the mission estimate differ sharply."),
         Snapshot("MAX LEO PAYLOAD", 22000, 95000, "kg", "SpaceX capabilities sheet and NASA SLS reference guide", "SLS Block One has higher listed orbital capacity."),
         Snapshot("ILLUSTRATIVE $/KG", 3364, 43158, "$/kg", "Calculated from SpaceX standard price and NASA OIG mission cost divided by published max LEO capacities", "Dividing by capacity still leaves a large difference.")),
        ("https://www.spacex.com/assets/media/Capabilities%26Services.pdf",
         "https://oig.nasa.gov/wp-content/uploads/2024/02/ig-22-003.pdf",
         "https://www.nasa.gov/wp-content/uploads/2022/03/sls_reference_guide_2022_web.pdf"),
    ),
}


def get_battle(topic: str) -> Battle | None:
    return WEEK_ONE.get(" ".join(topic.casefold().split()))


FOLLOWUP = {
    "Nvidia": "That gap put Nvidia first in the March ranking.",
    "OpenAI": "Those final rounds valued both companies near a trillion.",
    "Netflix": "The final gap exceeded one hundred seventy million accounts.",
    "Tesla": "The final gap was larger than Tesla's original lead.",
    "Microsoft": "The absolute dollar gap widened over these years.",
    "Amazon": "Their final reported totals were less than one percent apart.",
    "Falcon 9": "These ratios assume every kilogram of capacity is used.",
}

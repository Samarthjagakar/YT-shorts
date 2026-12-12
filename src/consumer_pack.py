"""Editorial inputs for the December consumer-price Shorts."""

from dataclasses import dataclass

LOUIS_VUITTON_TOPIC = "How Louis Vuitton Destroys Unsold Bags to Protect Billions"
TOPIC_ALIASES = {
    "how rolex makes billions selling fewer watches": "How Rolex Makes Billions Selling Fewer Watches Every Year",
    "how nike makes billions selling $200 sneakers": "How Much Profit Nike Actually Makes on $200 Jordans",
    "how ikea sells $20 furniture and makes billions": "How IKEA Sells $20 Tables and Still Makes Billions",
    "the dark economics of movie theater popcorn": "Why Movie Theater Popcorn Costs $12 (90% Profit Margin)",
}

TOPIC_QUERIES = {
    "How Much Profit Nike Actually Makes on $200 Jordans":
        ("Nike Air Jordan sneakers", "Air Jordan shoes", "Nike store sneakers"),
    "Why Arizona Iced Tea Still Costs 99 Cents After 30 Years":
        ("intitle:AriZona iced tea", "intitle:iced intitle:tea", "intitle:beverage intitle:can"),
    "How IKEA Sells $20 Tables and Still Makes Billions":
        ("IKEA LACK table", "IKEA furniture showroom", "IKEA flat pack", "IKEA store"),
    "Why Movie Theater Popcorn Costs $12 (90% Profit Margin)":
        ("intitle:popcorn intitle:bucket", "intitle:popcorn intitle:cinema", "intitle:popcorn machine"),
    "How Rolex Makes Billions Selling Fewer Watches Every Year":
        ("intitle:Rolex intitle:Submariner", "intitle:Rolex intitle:Datejust", "intitle:Rolex watch"),
    "What You Really Pay For in a $7 Chipotle Burrito Bowl":
        ("Chipotle burrito bowl", "Chipotle Mexican Grill food", "Chipotle Mexican Grill restaurant"),
    "Why Razor Blades Cost $25 When Handles Cost $5":
        ("Gillette cartridge razor", "Gillette razor blades", "cartridge shaving razor", "Gillette Mach3"),
    "How Red Bull Makes Billions Without Owning a Single Factory":
        ("intitle:Red intitle:Bull intitle:drink", "Red Bull drink cans", "Red Bull vending", "Red Bull Racing"),
    "Why Dyson Vacuums Cost $700 Compared to $100 Rivals":
        ("Dyson cordless vacuum", "Dyson vacuum cleaner", "vacuum cleaner appliance"),
    "How Trader Joe's Beats Walmart With Tiny Stores":
        ("Trader Joe's grocery store", "Trader Joe's grocery interior", "Walmart Supercenter"),
    "What $1,000 in Coca-Cola vs Pepsi 20 Years Ago Is Worth":
        ("Coca Cola Pepsi cans", "intitle:Coca-Cola intitle:bottle", "intitle:Pepsi intitle:can"),
    "Why Lego Bricks Cost So Much (And Make Insane Profit)":
        ("LEGO bricks", "LEGO sets bricks", "LEGO factory"),
    "How Uber Takes Almost Half of Your $30 Ride":
        ("intitle:Uber intitle:car", "intitle:Uber intitle:driver", "intitle:Uber rideshare", "intitle:taxi intitle:car"),
    "Why Airlines Make More Money From Credit Cards Than Flights":
        ("intitle:Delta intitle:Air intitle:Lines", "Delta Air Lines airport", "intitle:credit intitle:cards"),
    "How Netflix Charges $23 and Still Beats Cable TV":
        ("intitle:Netflix intitle:envelope", "intitle:Netflix television", "intitle:Netflix headquarters", "intitle:television intitle:screen"),
    "What You Really Pay For in a $150 Pair of Lululemon Leggings":
        ("intitle:Lululemon", "intitle:leggings yoga", "intitle:yoga intitle:leggings", "intitle:leggings sportswear"),
    LOUIS_VUITTON_TOPIC:
        ("intitle:Louis intitle:Vuitton intitle:bag", "Louis Vuitton storefront", "Louis Vuitton leather goods"),
}

SCENE_IMAGE_QUERIES = {
    "Nike": ("Air Jordan sneakers", "sneaker price tag", "shoe store shelves", "Nike flagship store",
             "Nike shoe display", "Nike product range", "Nike sports billboard", "Jordan shoe box", "Jordan basketball shoes"),
    "AriZona": ("Arizona iced tea can", "vintage Arizona tea", "Arizona 99 cent", "Arizona beverage display",
                "beverage can factory", "Arizona printed can", "Arizona iced tea bottles", "convenience store cooler", "Arizona green tea"),
    "IKEA": ("IKEA Lack table", "IKEA showroom tables", "flat pack furniture", "IKEA warehouse shelves",
             "cardboard furniture core", "IKEA assembly tools", "IKEA home showroom", "IKEA checkout lanes", "IKEA blue bag"),
    "Movie popcorn": ("cinema popcorn bucket", "theater concession counter", "popcorn kernels", "commercial popcorn machine",
                       "movie theater lobby", "movie theater tickets", "cinema soft drinks", "movie popcorn receipt", "movie theater seats"),
    "Chipotle": ("Chipotle burrito bowl", "Chipotle food ingredients", "burrito bowl assembly", "Chipotle kitchen staff",
                 "Chipotle restaurant counter", "Chipotle takeout bag", "Chipotle storefront", "Chipotle menu board", "Chipotle rice bowl"),
    "Razor blades": ("Gillette cartridge razor", "razor handle cartridge", "Gillette razor handle", "razor blade multipack",
                 "Gillette Mach3 head", "razor cartridge connector", "shaving products aisle", "safety razor blade", "Gillette razor display"),
    "Red Bull": ("Red Bull can", "energy drink packaging", "canned drink production", "Red Bull multipack",
                 "Red Bull refrigerator", "Red Bull Formula One", "Red Bull event", "Red Bull supermarket shelf", "cold Red Bull can"),
    "Dyson": ("Dyson cordless vacuum", "Dyson vacuum motor", "vacuum cyclone chamber", "Dyson display store",
              "vacuum attachment tools", "cordless vacuum battery", "Dyson air filter", "cordless vacuum aisle", "Dyson vacuum head"),
    "Trader Joe's": ("Trader Joe's storefront", "Walmart Supercenter exterior", "Trader Joe's grocery aisle", "grocery private label",
                     "Trader Joe's frozen food", "grocery delivery pallets", "Trader Joe's checkout", "Trader Joe's shopping bag", "Trader Joe's market"),
    "Coke vs Pepsi": ("Coca Cola Pepsi cans", "vintage Coca Cola advertising", "vintage Pepsi bottles", "Coca Cola bottling",
                           "Pepsi beverage shelf", "stock market ticker", "Coca Cola delivery truck", "Pepsi soda display", "cola glass bottles"),
    "LEGO": ("LEGO bricks closeup", "LEGO set box", "plastic injection mold", "LEGO toy factory", "LEGO brick dimensions",
             "LEGO licensed set", "LEGO flagship store", "LEGO bricks sorting", "LEGO play table"),
    "Uber": ("Uber rideshare car", "rideshare phone app", "Uber driver steering wheel", "city car traffic",
             "ride payment screen", "fuel pump display", "airport rideshare pickup", "Uber window sticker", "rideshare passenger pickup"),
    "Delta Air Lines": ("airline credit card", "Delta airport gate", "passenger airline cabin", "airline frequent flyer",
                 "airport credit lounge", "Delta payment card", "airplane boarding pass", "Delta aircraft taxiing", "airport departures board"),
    "Netflix": ("Netflix television screen", "Netflix DVD envelope", "cable television remote", "Netflix streaming menu",
                "Netflix household television", "cable television box", "Netflix subscription screen", "Netflix remote button", "television streaming device"),
    "lululemon": ("Lululemon yoga leggings", "stretch fabric closeup", "yoga apparel rack", "Lululemon storefront",
                  "retail price tag", "athletic clothing display", "Lululemon shopping bag", "yoga studio class", "Lululemon athletic wear"),
    "Louis Vuitton": ("Louis Vuitton handbag", "Louis Vuitton storefront", "Louis Vuitton leather workshop",
                      "Louis Vuitton Speedy", "LVMH handbag display", "leather repair workshop",
                      "Louis Vuitton silk scarf", "Louis Vuitton luggage", "Louis Vuitton boutique"),
}

PHOTO_SCENES = (0, 1, 3, 5, 7)
PHOTOS_PER_SHORT = len(PHOTO_SCENES)
PREFERRED_PHOTOS = {
    "Why Arizona Iced Tea Still Costs 99 Cents After 30 Years": ("Arizona drinks.jpg",),
    "Why Movie Theater Popcorn Costs $12 (90% Profit Margin)": ("Movie Theater Popcorn in Bucket.jpg",),
    "How Trader Joe's Beats Walmart With Tiny Stores":
        ("Trader Joe's Grocery Store Ann Arbor Michigan.JPG", "Walmart Supercenter - Stuart, FL.jpg"),
    "How Netflix Charges $23 and Still Beats Cable TV":
        ("Netflix button on a Google Chromecast with Google TV remote.jpg",),
    "Why Lego Bricks Cost So Much (And Make Insane Profit)": ("Lego Color Bricks.jpg",),
}


def consumer_topic(topic: str) -> str | None:
    key = " ".join(topic.casefold().split())
    return TOPIC_ALIASES.get(key) or next((name for name in TOPIC_QUERIES if name.casefold() == key), None)


def consumer_position(topic: str) -> int | None:
    name = consumer_topic(topic)
    return tuple(TOPIC_QUERIES).index(name) + 1 if name else None


@dataclass(frozen=True)
class ConsumerStory:
    brand: str
    title: str
    source: str
    sources: tuple[str, ...]
    beats: tuple[tuple[str, str, str], ...]

    @property
    def summary(self) -> str:
        return " ".join(line for line, _, _ in self.beats[1:])


SUBSCRIBE_LINE = "For more price breakdowns, hit subscribe."
OUTRO_SECONDS = 1.5
TARGET_SECONDS = 22.0
MIN_SECONDS = 20
MAX_SECONDS = 24

STORIES = dict(zip(TOPIC_QUERIES, (
    ConsumerStory("Nike", "How Much Does Nike Keep on $200 Jordans?", "Nike FY2026 annual report",
        ("https://investors.nike.com/_assets/_082c0a46160d97c30c75eae31f57999c/nike/db/950/9550/annual_report/Nike-Inc-2026-10K.pdf",), (
        ("What does Nike keep on two hundred dollar Jordans?", "$200", "What does Nike keep?"),
        ("That shelf price is what the shopper pays.", "$200", "Example retail price"),
        ("A sneaker store keeps its own retail margin.", "Retail margin", "Third-party shops take a cut"),
        ("Nike also sells shoes through its own stores.", "Nike Direct", "Nike sells direct, too"),
        ("Companywide gross margin was about forty-three percent.", "42.9%", "Nike FY2026 gross margin"),
        ("That figure covers the entire Nike business.", "Companywide", "Across products and channels"),
        ("Marketing and other overhead still come out.", "Overhead", "Gross margin comes before operating costs"),
        ("Nike keeps profit per pair private.", "Undisclosed", "Profit on one pair"),
    )),
    ConsumerStory("AriZona", "Why AriZona Still Prints 99¢ on the Can", "Associated Press · 2024",
        ("https://apnews.com/article/3fba226b8fcff6a843dc1fcbb108c4fe",), (
        ("Why does AriZona still print ninety-nine cents?", "99¢", "Why keep it printed?"),
        ("AriZona has sold tea since the nineties.", "Since 1992", "AriZona starts selling tea"),
        ("That number became part of the brand.", "99¢", "A recognizable price"),
        ("The owner chose to defend that price.", "Price promise", "A choice by the brand"),
        ("The company has worked on reducing costs.", "Lower costs", "Protect the shelf price"),
        ("The price is printed on certain cans.", "Marked cans", "Look for the printed price"),
        ("AriZona also sells cans without that marking.", "Unmarked cans", "The price can vary"),
        ("The store ultimately sets the shelf price.", "Store sets it", "The printed price is a suggestion"),
    )),
    ConsumerStory("IKEA", "How IKEA Makes a $20 Table Work", "IKEA LACK · FY2025 retail sales",
        ("https://www.ikea.com/us/en/p/lack-side-table-black-brown-80104268/",
         "https://www.ikea.com/global/en/newsroom/corporate/ikea-retail-sales-fy25-251016/"), (
        ("How can IKEA sell a twenty dollar table?", "$20", "The low-price table"),
        ("The LACK tabletop uses a paper honeycomb.", "Paper core", "Inside the LACK tabletop"),
        ("That structure helps keep the table light.", "Less weight", "A lightweight panel"),
        ("It's packed flat, so boxes stack easily.", "Flat pack", "Compact packaging"),
        ("You do the final assembly at home.", "Self assembly", "One step moves to the buyer"),
        ("IKEA reported over forty billion euros in sales.", "€44.6B", "Global IKEA retail sales, FY2025"),
        ("That's total retail sales across all products.", "Retail sales", "Worldwide across the range"),
        ("Low prices work when the system scales.", "Volume", "The design can be repeated at scale"),
    )),
    ConsumerStory("Movie popcorn", "Why Movie Theater Popcorn Can Cost $12", "AMC 2024 annual report",
        ("https://www.sec.gov/Archives/edgar/data/1411579/000141157925000042/amc-20241231x10k.htm",), (
        ("Why might movie popcorn cost twelve dollars?", "$12", "An example menu price"),
        ("The theater shares ticket revenue with distributors.", "Tickets", "Film exhibition has a licensing cost"),
        ("The concession stand has a different cost structure.", "Concessions", "Food and beverages"),
        ("The kernels are just one direct cost.", "Kernels", "One part of the order"),
        ("AMC reports food and beverage costs together.", "Combined", "AMC reports one category"),
        ("The filing doesn't isolate popcorn's profit margin.", "Popcorn only", "Margin undisclosed"),
        ("The theater still pays staff and rent.", "Labor + rent", "The business has overhead"),
        ("A high markup can help pay those bills.", "Markup", "Concessions help support the theater"),
    )),
    ConsumerStory("Rolex", "How Rolex Can Sell Fewer Watches and Still Grow", "Morgan Stanley estimates · WatchPro",
        ("https://usa.watchpro.com/tudor-sales-slump-by-23-but-rolex-turnover-ticks-up-5-to-chf-10-6-billion/",
         "https://www.hodinkee.com/articles/rolex-trimmed-production-in-2025-according-to-swiss-bank-vontobel"), (
        ("Can Rolex sell fewer watches and make more?", "Fewer watches?", "How Rolex can grow sales"),
        ("Rolex keeps its financial results private.", "Private", "Figures here are industry estimates"),
        ("Analysts estimate how many Rolex ships.", "Unit estimates", "Production trends come from analysts"),
        ("They estimated over ten billion Swiss francs.", "CHF 10.6B", "Estimated 2024 Rolex sales"),
        ("Higher prices can offset lower volume.", "Higher prices", "More revenue per sale"),
        ("So can a pricier product mix.", "Product mix", "The models sold also matter"),
        ("Profit is still a separate question.", "Sales", "Profit figures are private"),
        ("That is how revenue can outrun volume.", "Sales ≠ units", "Unit count is only half the equation"),
    )),
    ConsumerStory("Chipotle", "Where the Money Goes in a $7 Chipotle Bowl", "Chipotle FY2024 results",
        ("https://ir.chipotle.com/2025-02-04-CHIPOTLE-ANNOUNCES-FOURTH-QUARTER-AND-FULL-YEAR-2024-RESULTS",), (
        ("Where would seven dollars for a bowl go?", "$7", "An illustrative Chipotle bowl"),
        ("Think food, packaging, staff, and a storefront.", "The bill", "Four costs behind the counter"),
        ("Chipotle reports these costs across its restaurants.", "Chain averages", "FY2024 company disclosures"),
        ("Food and packaging ran about thirty percent.", "29.8%", "Food, beverage and packaging"),
        ("That would be about two dollars here.", "≈ $2.09", "Companywide rate applied to $7"),
        ("Labor and occupancy take their own cuts.", "Labor + rent", "Other operating costs"),
        ("Your bowl's exact cost depends on the order.", "Order varies", "Ingredients and location matter"),
        ("The menu price covers more than ingredients.", "Beyond food", "Ingredients are one line on the bill"),
    )),
    ConsumerStory("Razor blades", "Why Razor Refills Can Cost More Than the Handle", "Chicago Law Review · Gillette",
        ("https://lawreview.uchicago.edu/sites/default/files/78-1-Razors-and-Blades%20Myth%28s%29-Picker.pdf",
         "https://gillette.com/en-us/products/replacement-razor-blades"), (
        ("Why can blades cost more than the razor?", "$5 vs $25", "Illustrative shelf prices"),
        ("The handle is usually a one-time purchase.", "Handle", "One purchase to get started"),
        ("A dull cartridge makes you buy another.", "Refills", "A repeat purchase"),
        ("Often, only matching cartridges click into place.", "Compatibility", "Match the refill to your handle"),
        ("A refill pack contains multiple blades.", "Multi-pack", "Compare cost per cartridge"),
        ("Pay five up front, then twenty-five per pack.", "$5 + $25", "Illustrative handle and refill pack"),
        ("By your second refill, you've paid fifty-five.", "$55", "Handle plus two refill packs"),
        ("The repeat purchase drives the total cost.", "Total cost", "Look past the starter price"),
    )),
    ConsumerStory("Red Bull", "How Red Bull Sells Billions of Cans With Partners", "Red Bull company profile · Rauch",
        ("https://www.redbull.com/sg-en/energydrink/company-profile",
         "https://www.rauch.cc/career/rauch-in-arizona"), (
        ("Who fills the cans Red Bull sells?", "Red Bull", "Who fills the cans?"),
        ("The brand reports billions of cans sold.", "Billions", "Worldwide can sales"),
        ("Specialist partners help turn orders into inventory.", "Partners", "Drink production can be outsourced"),
        ("Rauch operates a beverage plant in Arizona.", "Rauch", "Beverage production partner"),
        ("Retailers then move cans into fridges and stores.", "Distribution", "From factory to fridge"),
        ("Red Bull builds demand through sports and events.", "Events", "One way the brand reaches buyers"),
        ("The partner handles production at that facility.", "Factory", "The bottler provides the equipment"),
        ("The drink and the brand do different jobs.", "Two jobs", "Build the product and build demand"),
    )),
    ConsumerStory("Dyson", "What a $700 Dyson Gets You Over a $100 Vacuum", "Dyson V15 Detect product specifications",
        ("https://www.dyson.com/vacuum-cleaners/cordless/v15/detect-yellow",
         "https://www.consumerreports.org/appliances/vacuum-cleaners/dyson-v15-detect/m403340/"), (
        ("What does a seven hundred dollar vacuum add?", "$700", "What the upgrade buys"),
        ("Take a Dyson cordless model as our example.", "V15 Detect", "An example premium model"),
        ("It lights up dust on hard floors.", "Illumination", "See fine dust on hard floors"),
        ("A sensor counts particles as you clean.", "Dust sensor", "Measures particles in use"),
        ("The display shows what the sensor picks up.", "Readout", "Feedback on the handle"),
        ("A basic vacuum can still pick up dirt.", "$100", "Illustrative budget buyer's price"),
        ("Compare filtration, attachments, and independent cleaning tests.", "Compare", "Check tests for your floor type"),
        ("The premium buys features as well as suction.", "Features", "Price alone can't tell you cleaning performance"),
    )),
    ConsumerStory("Trader Joe's", "How Trader Joe's Makes Tiny Stores Work", "Trader Joe’s FAQ · Walmart FY2026",
        ("https://www.traderjoes.com/home/about-us",
         "https://www.sec.gov/Archives/edgar/data/104169/000010416926000091/wmtfy26annualreport-final.pdf"), (
        ("Why does Trader Joe's keep its stores small?", "Tiny stores", "A different grocery strategy"),
        ("Walmart carries groceries and much more.", "Supercenter", "A wide assortment"),
        ("A Supercenter needs serious floor space.", "178,000 ft²", "Average Walmart U.S. Supercenter"),
        ("Trader Joe's puts more focus on groceries.", "Groceries", "A tighter selection"),
        ("Many items wear the Trader Joe's label.", "Store brands", "Private-label products"),
        ("A smaller selection needs fewer shelves.", "Fewer shelves", "Room for a compact layout"),
        ("Walmart still has the bigger national footprint.", "Scale", "Walmart operates across formats"),
        ("These stores win shoppers in different ways.", "Different trips", "Focused grocery run or a one-stop shop"),
    )),
    ConsumerStory("Coke vs Pepsi", "What $1,000 in Coca-Cola vs PepsiCo Became in 20 Years", "Total Real Returns · 2006–2025",
        ("https://totalrealreturns.com/n/KO,PEP",), (
        ("Who won over twenty years, Coke or Pepsi?", "$1,000", "Coca-Cola versus PepsiCo stock"),
        ("Put one thousand dollars into each stock.", "$1,000 each", "Starting balances"),
        ("Start with the closing prices in twenty oh five.", "Dec 2005", "Year-end starting point"),
        ("Reinvest dividends through the end of twenty twenty-five.", "Dec 2025", "Dividends reinvested"),
        ("Coke ended around sixty-four hundred dollars.", "≈ $6,373", "Coca-Cola total return"),
        ("Pepsi ended around fifty-four hundred dollars.", "≈ $5,319", "PepsiCo total return"),
        ("That's nominal dollars before taxes or fees.", "Nominal dollars", "Before inflation, taxes and fees"),
        ("Coke finished ahead by about a thousand.", "≈ $1,054", "Coca-Cola’s lead at the end"),
    )),
    ConsumerStory("LEGO", "Why LEGO Is Expensive and How Much It Earns", "LEGO 2025 annual report",
        ("https://www.lego.com/en-za/aboutus/news/2026/march/the-lego-group-delivers-record-results-in-2025-driven-by-strong-brand-and-innovative-portfolio",
         "https://www.lego.com/cdn/cs/aboutus/assets/blte543dd46714c9226/The_LEGO_Group_2025_Annual_Report.pdf"), (
        ("Why are those little LEGO bricks so pricey?", "LEGO", "What goes into the price?"),
        ("The shapes have to fit together consistently.", "Fit", "Bricks need to interlock"),
        ("Each set also needs design and packaging.", "Set design", "A box includes more than basic bricks"),
        ("Some sets add licensed characters and worlds.", "Licenses", "Some sets use outside franchises"),
        ("LEGO reported over eighty billion Danish kroner in sales.", "DKK 83.5B", "2025 revenue"),
        ("Operating profit topped twenty billion kroner.", "DKK 22.0B", "2025 operating profit"),
        ("That works out to about twenty-six percent.", "26.3%", "Group operating margin"),
        ("That is the margin across the company.", "Group margin", "Per-set profit is undisclosed"),
    )),
    ConsumerStory("Uber", "Does Uber Take Half of Your $30 Ride?", "Uber Q4 2025 results",
        ("https://investor.uber.com/news-events/news/press-release-details/2026/Uber-Announces-Results-for-Fourth-Quarter-and-Full-Year-2025/",), (
        ("Does Uber take half your thirty dollar fare?", "$30", "Does Uber keep half?"),
        ("The app shows you a single upfront price.", "Upfront fare", "What the rider sees"),
        ("Driver earnings and other charges vary by trip.", "Driver pay", "The split varies"),
        ("Uber reports bookings and revenue for rides.", "Mobility", "Uber’s rides segment"),
        ("Revenue was about thirty percent of bookings.", "29.9%", "Q4 2025 Mobility revenue ÷ bookings"),
        ("That ratio is an overall accounting measure.", "Overall ratio", "Across Uber’s Mobility segment"),
        ("A specific trip has its own breakdown.", "One ride", "Fees and payouts vary"),
        ("There is no single cut for every ride.", "Variable split", "One ratio can't explain every fare"),
    )),
    ConsumerStory("Delta Air Lines", "How Delta Makes Billions From Credit Cards", "Delta FY2025 results",
        ("https://ir.delta.com/news/news-details/2026/Delta-Air-Lines-Announces-December-Quarter-and-Full-Year-2025-Financial-Results/default.aspx",), (
        ("How does Delta make money from credit cards?", "Delta + Amex", "The money behind miles"),
        ("The card earns miles when you spend.", "Card spend", "Eligible purchases earn miles"),
        ("American Express pays Delta under their partnership.", "Amex pays", "The co-branded card agreement"),
        ("Delta reported eight point two billion dollars.", "$8.2B", "2025 American Express remuneration"),
        ("That figure is money from the partnership.", "Partner payments", "Remuneration includes multiple benefits"),
        ("It doesn't measure profit from those cards.", "Card profit", "Separate margin undisclosed"),
        ("Flight revenue is reported on a different basis.", "Flight revenue", "A separate reporting measure"),
        ("Loyalty is a big business alongside flying.", "Loyalty", "Another way for the airline to earn"),
    )),
    ConsumerStory("Netflix", "How Netflix Got Viewers to Pay $23 a Month", "Netflix pricing · Nielsen, May 2025",
        ("https://www.cbsnews.com/news/netflix-price-increase-2023/",
         "https://help.netflix.com/en/node/24926",
         "https://www.nielsen.com/news-center/2025/streaming-reaches-historic-tv-milestone-eclipses-combined-broadcast-and-cable-viewing-for-first-time/"), (
        ("What made people pay twenty-three dollars for Netflix?", "$23", "A former U.S. Premium price"),
        ("That was an earlier price for Premium.", "$22.99", "Historical U.S. list price"),
        ("The price depended on the tier you chose.", "Tiered plans", "Premium was the top tier"),
        ("Premium adds features like four K viewing.", "4K", "Available on supported content and devices"),
        ("Americans kept spending more screen time streaming.", "Streaming", "U.S. TV viewing shifted"),
        ("Streaming passed cable and broadcast combined that May.", "44.8%", "Streaming share, May 2025"),
        ("That's all streaming services together, including Netflix.", "All streaming", "A combined share across platforms"),
        ("Netflix is one part of that broader shift.", "One service", "Streaming extends well beyond Netflix"),
    )),
    ConsumerStory("lululemon", "What Goes Into a $150 Pair of lululemon Leggings", "lululemon FY2025 annual report",
        ("https://corporate.lululemon.com/newsroom/press-releases/2026/03-17-2026-200620717",
         "https://corporate.lululemon.com/~/media/Files/L/Lululemon/investors/annual-reports/lululemon-2025-annual-report.pdf"), (
        ("What does a hundred fifty dollar legging include?", "$150", "An example premium price"),
        ("Fabric and construction are only the start.", "Fabric", "One element of the product"),
        ("There is design, distribution, and store space.", "Beyond fabric", "More costs go into the business"),
        ("Companywide gross margin was about fifty-seven percent.", "56.6%", "lululemon FY2025 gross margin"),
        ("That covers the mix of products it sells.", "Across products", "Companywide figure"),
        ("It comes before selling and administrative costs.", "Gross margin", "Before selling and administrative expense"),
        ("The exact cost of this pair stays private.", "Per pair", "Unit cost undisclosed"),
        ("That shelf price supports the whole business.", "Shelf price", "The fabric is one part of the price"),
    )),
    ConsumerStory("Louis Vuitton", "Does Louis Vuitton Destroy Unsold Bags?", "LVMH 2025 universal registration document",
        ("https://urd.lvmh.com/en/2025",), (
        ("Does Louis Vuitton really destroy unsold bags?", "Unsold bags?", "The claim about Louis Vuitton"),
        ("The rumor mixes scarcity with an unproven claim.", "The rumor", "Look for evidence of a routine practice"),
        ("Public reports give us a narrower picture.", "Public record", "LVMH’s sustainability disclosures"),
        ("LVMH describes ways to reuse unsold goods.", "Reuse", "Groupwide measures in its reporting"),
        ("It also describes recycling materials across brands.", "Materials", "Programs span multiple fashion houses"),
        ("Vuitton reports repair programs for existing products.", "Repair", "Another part of the product lifecycle"),
        ("Those disclosures leave details about individual bags open.", "Open question", "Group reporting has limits"),
        ("That is where the documentary starts digging.", "The full story", "What can we establish?"),
    )),
), strict=True))

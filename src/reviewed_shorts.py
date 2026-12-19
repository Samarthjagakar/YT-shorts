from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewedShort:
    title: str
    heading: tuple[str, str]
    note: str
    description: str
    sources: tuple[str, ...]
    beats: tuple[tuple[str, str], ...]
    comparison: tuple[tuple[str, str, str], tuple[str, str, str]]
    hands: str
    shots: tuple[str, ...]


REVIEWED_SHORTS = {
    "how walmart sells a full holiday meal for $3.50 per person": ReviewedShort(
        "How Walmart’s $35 Holiday Dinner Feeds Ten",
        ("WALMART'S HOLIDAY HAM", "$3.50 PER PERSON"),
        "Walmart Holiday Ham Meal Basket announcement, November 2026",
        "Walmart estimates about $35 for its 2026 Holiday Ham Meal Basket, or $3.50 per person for ten servings. "
        "It includes ingredients to cook at home and the estimate covers featured items before any pickup or delivery fees.",
        ("https://corporate.walmart.com/news/2026/11/walmart-holiday-ham-meal-basket",),
        (("Walmart's $35 ham basket makes a holiday dinner for ten.", "Holiday ham basket"),
         ("The basket serves ten, with nineteen items and ham as the centerpiece.", "How many it feeds"),
         ("Walmart says two thirds of the items are discounted, including brand name products.", "Where the savings come from"),
         ("Add sides like green beans, corn muffins, and cookies for dessert.", "What comes in the basket"),
         ("That's ingredients for ten before any delivery fees, with the cooking left to you.", "Ingredients to cook at home")),
        (("10", "Servings", "serves ten"), ("2/3", "Items on rollback", "two thirds")),
        "the same home cook wearing a cream linen sleeve and navy apron",
        ("Hero overhead photo of a glazed spiral sliced holiday ham with pineapple rings, bowls of green beans "
         "and mashed potatoes on a warm wooden dining table, bright window light",
         "Side angle close shot of the same pineapple glazed spiral ham, with softly blurred ceramic plates behind it",
         "Top down product photo of a grocery basket with wrapped boneless ham, a bag of russet potatoes, "
         "bagged carrots, boxes of muffin mix and canned pineapple on a wooden kitchen counter, no visible labels",
         "Overhead editorial image of grocery ingredients for holiday ham, elbow macaroni, a can of pineapple, "
         "fresh carrots and potatoes, arranged neatly on a wooden countertop, no lettering",
         "Close shot of ingredient bags of green beans and carrots beside elbow pasta and a sealed ham "
         "on a wooden countertop, natural grocery product photography",
         "Close still life of cooked green beans, golden corn muffins, and round sugar cookies on three ceramic plates",
         "Freshly cooked glazed spiral ham on a wooden cutting board with a serving fork and small dish of pineapple",
         "Hero shot of the original holiday ham and roast side dishes across a warm wooden dining table, window light"),
    ),
    "why arizona iced tea still costs 99 cents after 30 years": ReviewedShort(
        "How AriZona Keeps Its Famous 99-Cent Can",
        ("ARIZONA ICED TEA", "STILL PRINTS 99¢"),
        "AriZona founder interview and retail pricing coverage",
        "AriZona still prints its suggested 99-cent price on some cans and saves money by making the cans thinner. "
        "Retailers can set their own prices.",
        ("https://fortune.com/2024/06/27/arizona-iced-tea-price-founder-explains/",
         "https://apnews.com/article/3fba226b8fcff6a843dc1fcbb108c4fe"),
        (("AriZona still prints $0.99 right on its famous can.", "The price on the can"),
         ("AriZona has kept that suggested price on cans for decades.", "What the number means"),
         ("One way it saves money is by making the aluminum cans thinner.", "The change in the can"),
         ("Shops can charge more, even when the can has a price printed on it.", "Stores set their prices"),
         ("So the number can stay the same while the can itself changes.", "Same price, different can")),
        (("99¢", "Suggested price", "suggested price"), ("THINNER", "Aluminum cans", "cans thinner")),
        "the same beverage stocker with a muted green sleeve",
        ("Hero close-up of one tall pastel teal iced-tea can with pink cherry-blossom art on a glossy shelf",
         "Close view of tall teal iced-tea cans with cherry-blossom art lined up on a convenience-store shelf",
         "Macro on the pull tab and brushed aluminum rim of a teal beverage can",
         "Extreme macro on the thin wall of a clean empty aluminum beverage can sample",
         "Rows of the same cherry-blossom teal cans moving through a stainless canning line",
         "Tall teal iced-tea can in sharp focus beside a plain card terminal at a shop counter",
         "Three-quarter close-up on two matching teal cans with pink cherry-blossom art in a grocery chiller",
         "Single tall teal cherry-blossom iced-tea can on the original glossy shelf, hero lighting"),
    ),
    "how ikea sells $20 tables and still makes billions": ReviewedShort(
        "Why IKEA Ships Your Table Without Its Legs Attached",
        ("IKEA'S TABLE TRICK", "SHIP IT FLAT"),
        "IKEA value chain and flat-pack design history",
        "IKEA designs furniture to fit in flat boxes that save space and lower transport costs. "
        "Customers attach the legs after the last mile.",
        ("https://www.ikea.com/global/en/our-business/how-we-work/the-ikea-value-chain/",
         "https://www.ikea.com/global/en/newsroom/corporate/ikea-thanks-for-the-first-75-wonderful-years-180728/"),
        (("IKEA saves money by shipping tables without legs attached.", "The legs come separately"),
         ("Ship it assembled and the truck carries a lot of empty space.", "Assembled tables"),
         ("Pack the legs next to the top, and flat boxes stack much tighter.", "Flat-packed tables"),
         ("That lets IKEA fit more tables on a truck and cut shipping costs.", "More furniture per truck"),
         ("The table only takes up its full space once you put it together.", "Assembly happens at home")),
        (("ASSEMBLED", "More empty space", "ship it assembled"), ("FLAT PACK", "Stacks tighter", "flat boxes")),
        "the same furniture assembler with navy sleeves and grey work gloves",
        ("Overhead product still life of an unassembled solid white square IKEA LACK tabletop and four separate "
         "solid white rectangular legs, all parts lying flat on a warm wood workbench, no glass or metal",
         "Wide warehouse view of fully assembled square white side tables with long empty areas beneath each top",
         "Overhead view of an open slim cardboard carton containing one square white tabletop and four packed white legs",
         "Low macro view of four slim stackable kraft cartons with crisp edges stacked in a warehouse",
         "Rear view into a delivery truck tightly stacked with wide flat furniture cartons, no people",
         "Close-up of a gloved hand screwing one square white leg into a simple white tabletop at home",
         "Square white side table standing fully assembled in a softly lit living room, close three-quarter view",
         "Overhead view of a solid white square IKEA LACK tabletop and four detached solid white rectangular "
         "legs laid flat on pale wood, matte white surfaces, no glass or metal"),
    ),
    "why movie theater popcorn costs $12 (90% profit margin)": ReviewedShort(
        "Where $10 at AMC's Snack Counter Goes",
        ("$10 AT THE MOVIES", "THE SNACK MATH"),
        "AMC worldwide food and beverage results, fiscal 2025",
        "AMC spent about 20% of its 2025 concession revenue on food and beverage costs. "
        "In a $10 example, that leaves about $8 before the theater pays its other bills.",
        ("https://www.sec.gov/Archives/edgar/data/1411579/000141157926000016/amc-20251231x10k.htm",),
        (("A $10 snack sale averages $2 in food costs.", "A ten-dollar example"),
         ("In 2025, AMC spent about two dollars per ten on food and drinks.", "Food and drink cost"),
         ("That leaves about eight dollars before the theater pays for staff and other bills.", "Before other bills"),
         ("That's across the snack counter, from the popcorn to the fountain drinks.", "All concessions"),
         ("That's why the snack counter matters even after you've bought a ticket.", "Why snacks matter")),
        (("$2", "Food and drink cost", "two dollars"), ("$8", "Before other expenses", "eight dollars")),
        "the same concession worker with a burgundy sleeve and clear food-service gloves",
        ("Hero close-up of a red-and-white popcorn carton overflowing with fresh popcorn beside a fountain drink",
         "Fresh popcorn tumbling from a stainless cinema popcorn kettle into a red-and-white carton",
         "Close-up on a metal scoop and popcorn kernels beside the same red-and-white popcorn carton",
         "Red-and-white popcorn carton and fountain soda cup on a brushed steel cinema concession counter",
         "Wide cinema concession workstation with a glowing popcorn machine, clean equipment and no people",
         "Tight overhead still life of a bag of popcorn, candy and a soda cup on a dark cinema counter",
         "Red-and-white popcorn carton in close foreground against blurred rows of red cinema seats",
         "Red-and-white popcorn carton filled to the rim beside a fountain soda cup under warm light"),
    ),
    "what you really pay for in a $7 chipotle burrito bowl": ReviewedShort(
        "What Chipotle's Costs Look Like on a $7 Sale",
        ("$7 BURRITO BOWL", "WHERE THE MONEY GOES"),
        "Chipotle fiscal 2025 company-wide cost ratios",
        "Applying Chipotle's 2025 company-wide cost shares to an illustrative $7 sale gives about $2.07 for "
        "food, drinks and packaging and $1.76 for labor. The rest still has to cover the other bills.",
        ("https://www.sec.gov/Archives/edgar/data/1058090/000105809026000009/cmg-20251231.htm",),
        (("A $7 bowl pays for more than your lunch.", "A seven-dollar example"),
         ("Using Chipotle's averages, about $2.07 goes to food, drinks and packaging.", "Food and packaging"),
         ("Labor takes about $1.76 in that same seven dollar example.", "Cost of labor"),
         ("The rest still has to cover rent, equipment and other bills.", "More expenses remain"),
         ("So the money left after the bowl is made still has work to do.", "Where the money goes")),
        (("$2.07", "Food and packaging", "$2.07"), ("$1.76", "Labor", "$1.76")),
        "the same kitchen worker with maroon sleeves and clear food-service gloves",
        ("Hero overhead image of a brown fiber burrito bowl filled with rice, black beans, grilled chicken and salsa",
         "Three-quarter view of a Chipotle-style oval tan molded-fiber disposable takeout bowl of rice and "
         "grilled chicken on a stainless fast-casual serving line, no metal or glass bowls",
         "Overhead view of fresh rice, beans, grilled chicken and salsa in stainless ingredient pans",
         "Close-up of a scoop of grilled chicken landing in a brown fiber bowl of rice and black beans",
         "Gloved hands adding tomato salsa to an oval tan molded-fiber disposable Chipotle-style bowl with "
         "grilled chicken, rice and black beans, solid tan paper container, no glass",
         "Finished grilled chicken and rice burrito bowl in a tan molded-paper takeout tray on a clean "
         "counter; a detached flat foil lid is next to it, no foil around the bowl",
         "Oval tan molded-fiber disposable takeout bowl of grilled chicken, black beans, rice and salsa "
         "on a light wood restaurant table, no metal or glass bowls",
         "Hero close-up of a brown fiber burrito bowl with rice, beans, chicken and salsa, evening restaurant light"),
    ),
    "why razor blades cost $25 when handles cost $5": ReviewedShort(
        "Why Razor Handles Keep Selling You Blades",
        ("BUY THE HANDLE ONCE", "KEEP BUYING REFILLS"),
        "Gillette product compatibility and razor-market history",
        "A cartridge razor separates the reusable handle from the piece that wears out. "
        "Replacing it with a compatible refill creates another sale while you keep the same handle.",
        ("https://gillette.com/en-us/products/razors-trimmers-and-blades/fusion5-razor-8ct",
         "https://lawreview.uchicago.edu/print-archive/razors-and-blades-myths"),
        (("Your razor handle can outlast dozens of its blades.", "One handle, many blades"),
         ("When the blade goes dull, the whole handle can stay right there.", "Keep the handle"),
         ("Snap on a matching refill and the same razor makes another sale.", "Replace the cartridge"),
         ("For example, a Fusion handle works with cartridges from its blade family.", "Compatibility matters"),
         ("Every time the blade wears out, the handle is still ready for another refill.", "Why the sale repeats")),
        (("KEEP", "Reusable handle", "whole handle"), ("REPLACE", "Compatible refill", "matching refill")),
        "the same product demonstrator with a dark blue cotton cuff",
        ("Overhead photograph of a manual Gillette Fusion5 wet-shaving razor and a matching cartridge. "
         "A long slim straight wand handle has a black rubber grip and a short T-shaped orange five-blade "
         "head across one end. Full length of handle visible, no electric shaver",
         "One manual Gillette Fusion5 wet razor with a long slim wand handle and small orange T-shaped head, "
         "lying diagonally above a light stone bathroom counter, no electric devices",
         "Manual Gillette Fusion5 wet razor disassembled on stone. A slim black wand handle lies flat, with "
         "its detached small rectangular orange five-blade T-shaped head lying next to it",
         "Close overhead photograph of a manual Gillette Fusion5 wet razor, its black narrow handle with "
         "small rectangular orange and grey five-blade cartridge attached at the narrow end, no electric parts",
         "Manual Gillette Fusion5 wet razor lying next to a tray of three matching rectangular orange "
         "shaving head refills, each a small flat head with five parallel blade edges, no cylindrical parts",
         "Overhead shot of three identical rectangular Gillette Fusion5 five-blade refill heads with orange "
         "rubber edges and parallel blades, one slim black manual razor handle beside them, no electric parts",
         "One slim black manual Gillette Fusion5 wet razor with an orange T-shaped head and a tray of spare "
         "matching flat rectangular cartridge heads, on a clean light stone counter, no electric devices",
         "Manual Gillette Fusion5 wet razor photographed diagonally, full slender rubber wand handle and "
         "small orange T-shaped cartridge head in view, no electric parts, soft spotlight"),
    ),
}

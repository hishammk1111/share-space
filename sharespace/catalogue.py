"""Catalogue fixtures and content-based recommendations."""
import math
import re
from collections import Counter

CATEGORIES = ["Photography", "Outdoors", "Music", "Occasion wear", "Jewellery", "Fitness", "Home", "Other"]

# Title, category, offer, daily/sale price and deposit in rupees, area, tags, description, photo.
SAMPLES = [
    ("Mirrorless camera kit", "Photography", "rent", 350, 1000, "Cubbon Park Metro entrance, Bengaluru", "photography camera travel portrait filmmaking", "A compact silver mirrorless camera with a standard lens, charged battery and shoulder strap. Ready for the next photo walk.", "camera"),
    ("Two-person dome tent", "Outdoors", "rent", 180, 500, "Lalbagh West Gate, Bengaluru", "camping hiking outdoors backpacking", "An easy-pitch dome tent with a rain cover, poles and pegs. Packs down into a carry bag for weekend trips.", "tent"),
    ("Acoustic guitar", "Music", "rent", 120, 400, "Rangashankara entrance, Bengaluru", "music acoustic rehearsal performance", "A full-size steel-string acoustic with a warm tone. A soft gig bag and a spare pick are included.", "guitar"),
    ("Embroidered bridal lehenga", "Occasion wear", "rent", 650, 1500, "Lalbagh East Gate, Bengaluru", "bridal wedding ceremony festive styling", "Burgundy embroidered lehenga with a matching blouse. Arrange a fitting at pickup before your event.", "lehenga"),
    ("Gold-tone jhumka earrings", "Jewellery", "sale", 260, 0, "Lalbagh East Gate, Bengaluru", "bridal wedding ceremony festive styling", "A lightweight pair of bell-shaped statement earrings for weddings and festive outfits.", "earrings"),
    ("Dumbbell pair", "Fitness", "rent", 65, 250, "Kanteerava Stadium entrance, Bengaluru", "fitness strength workout training homegym", "A pair of fixed-weight dumbbells with textured handles for strength training at home.", "weights"),
    ("Resistance band set", "Fitness", "sale", 220, 0, "Kanteerava Stadium entrance, Bengaluru", "fitness strength workout training homegym", "Three resistance levels for stretching, warm-ups and strength sessions.", "bands"),
    ("Compact travel tripod", "Photography", "sale", 450, 0, "Cubbon Park Metro entrance, Bengaluru", "photography camera travel portrait filmmaking", "A folding tripod with adjustable legs and a quick-release plate for steady camera work.", "tripod"),
    ("Adjustable desk lamp", "Home", "sale", 300, 0, "State Central Library entrance, Bengaluru", "study reading desk lighting", "An olive-green task lamp with an adjustable arm. Ideal for a study desk or reading corner.", "lamp"),
]

ADDITIONAL_SAMPLES = [
    ("Canvas daypack", "Outdoors", "sale", 420, 0, "Lalbagh West Gate, Bengaluru", "hiking daypack backpack", "A teal canvas backpack with adjustable shoulder straps for short hikes.", "backpack"),
    ("Soprano ukulele", "Music", "rent", 80, 350, "Rangashankara entrance, Bengaluru", "music rehearsal ukulele", "A compact mahogany ukulele with four strings for practice sessions.", "ukulele"),
    ("Cast iron kettlebell", "Fitness", "rent", 50, 200, "Kanteerava Stadium entrance, Bengaluru", "strength training kettlebell", "A blue cast iron kettlebell with a wide handle.", "kettlebell"),
    ("Folding wooden stool", "Home", "sale", 350, 0, "State Central Library entrance, Bengaluru", "seating folding furniture", "A wooden stool that folds flat for storage between uses.", "stool"),
    ("Compact binoculars", "Outdoors", "rent", 90, 400, "Lalbagh East Gate, Bengaluru", "birdwatching hiking optics", "A pair of compact black binoculars for birdwatching in the park.", "binoculars"),
]

STOP = set("a an and are as at be by for from in into is it of on or the to with your can before after".split())

def tokens(value):
    """Split text into lowercase words, dropping stop words and single characters."""
    return [word for word in re.findall(r"[^\W_]+", value.casefold()) if len(word) > 1 and word not in STOP]


def _tfidf_vectors(catalogue):
    """Build one unit-length TF-IDF vector per visible listing, keyed by listing ID."""
    term_counts = {}
    document_frequency = Counter()
    for item in catalogue:
        # TF counts occurrences within one listing. Count activity tags twice so
        # a seller's intended use (e.g. "bridal") carries more weight.
        listing_text = " ".join((item["title"], item["description"], item["category"]))
        counts = Counter(tokens(listing_text) + 2 * tokens(item["tags"]))
        term_counts[item["id"]] = counts

        # DF counts listings containing a term. Four uses of "camera" in one
        # listing still contribute just one to its document frequency.
        document_frequency.update(counts.keys())

    # Smoothed IDF = 1 + ln((1 + number of documents) / (1 + DF)).
    # A term in every document gets a weight of 1.
    document_count = len(term_counts)
    inverse_document_frequency = {
        term: 1 + math.log((1 + document_count) / (1 + frequency))
        for term, frequency in document_frequency.items()
    }
    vectors = {}
    for listing_id, counts in term_counts.items():
        weights = {term: count * inverse_document_frequency[term] for term, count in counts.items()}
        # Divide by the Euclidean length so a longer description doesn't win
        # simply by accumulating larger counts. An empty document stays {}.
        length = math.sqrt(math.fsum(weight ** 2 for weight in weights.values()))
        vectors[listing_id] = {term: weight / length for term, weight in weights.items()}
    return vectors


def recommend(source, catalogue, limit=3):
    """Rank available sale items against the listing the shopper is viewing.

    Both sides use the same vocabulary and IDF weights fitted to the current
    catalogue. The item detail page shows the strongest shared terms under
    each recommendation in "Goes with this item".
    """
    vectors = _tfidf_vectors(catalogue)
    source_vector = vectors.get(source["id"])
    if not source_vector:
        return []

    ranked = []
    source_tags = set(tokens(source["tags"]))
    for item in catalogue:
        if item["id"] == source["id"] or item["kind"] != "sale" or not item["available"]:
            continue
        # An accessory can match across categories: bridal clothing and jewellery
        # share an occasion. Require a category or tag in common before scoring.
        if item["category"] != source["category"] and source_tags.isdisjoint(tokens(item["tags"])):
            continue

        # Cosine similarity is the dot product of the two unit vectors.
        # A word missing from either listing contributes zero, so we only
        # multiply weights for shared words. The same products explain the score.
        candidate_vector = vectors[item["id"]]
        shared_terms = source_vector.keys() & candidate_vector.keys()
        contributions = {
            term: source_vector[term] * candidate_vector[term] for term in shared_terms
        }
        score = math.fsum(contributions.values())
        if score > 0:
            strongest_terms = sorted(contributions, key=lambda term: (-contributions[term], term))[:3]
            ranked.append({**item, "score": score, "matched": strongest_terms})

    # Rank at full precision. Use listing ID to make ties reproducible, then
    # round the score for the API response.
    ranked.sort(key=lambda item: (-item["score"], item["id"]))
    return [{**item, "score": round(item["score"], 4)} for item in ranked[:limit]]

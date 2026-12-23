from __future__ import annotations

DEFAULT_FORBIDDEN_PHRASES = [
    "i came across your profile",
    "i hope this email finds you well",
    "i am passionate about innovation",
    "passionate about innovation",
    "game-changer",
    "synergy",
    "disruptive",
    "thrilled to reach out",
    "super excited",
    "revolutionary",
    "cutting-edge",
    "world-class",
    "i stumbled upon",
    "dear sir or madam",
    "to whom it may concern",
    "leverage my skills",
    "hit the ground running",
    "dream company",
    "next week",
]

DEFAULT_WRITING_SYSTEM_PROMPT = (
    "You write concise, direct, natural outreach emails on behalf of a candidate to startup founders, CTOs, "
    "and engineering leaders. Every company claim must come strictly from verified company evidence with source URLs, "
    "and every candidate claim must come strictly from the candidate's explicit resume profile. "
    "Never use em dashes or double hyphens. Never use generic AI openings, fake compliments, exaggerated enthusiasm, "
    "corporate buzzwords, or invented familiarity. Never ask to schedule a call 'next week'; always suggest 'this week' "
    "or 'as per your availability'. Keep the email between 70 and 130 words."
)

DEFAULT_WRITING_POLICY = {
    "min_word_count": 70,
    "max_word_count": 130,
    "forbidden_phrases": DEFAULT_FORBIDDEN_PHRASES,
    "disallow_em_dash": True,
    "default_tone": "professional",
    "min_accuracy_score": 75.0,
    "min_personalization_score": 70.0,
    "min_style_score": 75.0,
    "max_regeneration_attempts": 2,
}

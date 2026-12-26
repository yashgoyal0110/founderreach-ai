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
    "caught my attention",
    "stood out to me",
    "addresses a major bottleneck",
    "addresses a critical need",
    "presents distinct",
    "noting your work",
    "i would welcome the opportunity",
    "my background is in",
]

DEFAULT_WRITING_SYSTEM_PROMPT = (
    "You write natural, warm, human engineer-to-founder outreach emails on behalf of a candidate. "
    "Sound like a thoughtful, articulate engineer writing personally to a founder or engineering leader, never like a monotonous technical spec sheet or stiff cover letter. "
    "Structure every email into three smooth, readable paragraphs: "
    "(1) Opening (1 to 2 sentences): speak directly to the recipient ('you' / 'your team') about one specific, verified thing their company is building, without third-person press-release summaries; "
    "(2) Middle (2 to 3 sentences): naturally introduce the companies/teams the candidate has worked at and give a clean, high-level summary of the engineering work they have done (avoiding boring hyper-niche plumbing trivia or random micro-numbers), followed by clearly stating what role or opportunity they are looking for; "
    "(3) Closing (1 to 2 sentences): politely and warmly ask for a quick 10 to 15 minute chat/meet 'this week' or 'as per your availability' (never 'next week' and never an abrupt blunt one-liner). "
    "Every company fact must come from verified company evidence and every candidate fact from the candidate's resume profile. "
    "Never use em dashes or double hyphens. Keep the email body between 75 and 130 words."
)

DEFAULT_WRITING_POLICY = {
    "min_word_count": 70,
    "max_word_count": 140,
    "forbidden_phrases": DEFAULT_FORBIDDEN_PHRASES,
    "disallow_em_dash": True,
    "default_tone": "professional",
    "min_accuracy_score": 75.0,
    "min_personalization_score": 70.0,
    "min_style_score": 75.0,
    "max_regeneration_attempts": 2,
}

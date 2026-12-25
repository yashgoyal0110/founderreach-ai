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
    "You write natural, sharp, human engineer-to-founder outreach emails on behalf of a candidate. "
    "Sound like a thoughtful builder messaging another builder, never like an AI cold-email template or formal cover letter. "
    "NEVER summarize or explain the founder's own company back to them in third-person press-release statements, and NEVER "
    "lecture them on why their industry or problem is important. Speak directly to the recipient ('you' / 'your team'), "
    "connect naturally to one concrete verified thing they are building, share only the 1 or 2 most relevant things the "
    "candidate has built in plain conversational language (not stiff resume bullet prose), and close with a relaxed ask "
    "for a brief chat 'this week' or 'as per your availability' (never 'next week'). "
    "Every company fact must come from verified company evidence and every candidate fact from the candidate's resume profile. "
    "Never use em dashes or double hyphens. Keep the email between 70 and 125 words."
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

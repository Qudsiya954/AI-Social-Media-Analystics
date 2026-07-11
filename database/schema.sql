CREATE TABLE IF NOT EXISTS posts (
    post_id SERIAL PRIMARY KEY,
    source_post_id TEXT NOT NULL,
    platform VARCHAR(30) NOT NULL,
    entity VARCHAR(255),
    author_handle VARCHAR(100),
    author_followers INTEGER,
    raw_text TEXT NOT NULL,
    cleaned_text TEXT NOT NULL,
    hashtags TEXT[] NOT NULL DEFAULT '{}',
    mentions TEXT[] NOT NULL DEFAULT '{}',
    char_count INTEGER NOT NULL,
    uppercase_ratio NUMERIC(6, 2) NOT NULL,
    emoji_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_posts_platform_source
        UNIQUE (platform, source_post_id),

    CONSTRAINT chk_author_followers_nonnegative
        CHECK (author_followers IS NULL OR author_followers >= 0)
);

CREATE TABLE IF NOT EXISTS engagement_metrics (
    metric_id SERIAL PRIMARY KEY,
    post_id INTEGER NOT NULL
        REFERENCES posts(post_id) ON DELETE CASCADE,
    likes INTEGER NOT NULL DEFAULT 0,
    shares INTEGER,
    comments INTEGER NOT NULL DEFAULT 0,
    views INTEGER,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_likes_nonnegative
        CHECK (likes >= 0),

    CONSTRAINT chk_shares_nonnegative
        CHECK (shares IS NULL OR shares >= 0),

    CONSTRAINT chk_comments_nonnegative
        CHECK (comments >= 0),

    CONSTRAINT chk_views_nonnegative
        CHECK (views IS NULL OR views >= 0)
);

CREATE TABLE IF NOT EXISTS sentiment_analysis (
    sentiment_id SERIAL PRIMARY KEY,
    post_id INTEGER NOT NULL UNIQUE
        REFERENCES posts(post_id) ON DELETE CASCADE,
    sentiment_label VARCHAR(20) NOT NULL,
    confidence_score NUMERIC(5, 4),
    model_version VARCHAR(50) NOT NULL DEFAULT 'baseline-v1',
    analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hashtag_recommendations (
    recommendation_id SERIAL PRIMARY KEY,
    antecedent_hashtag VARCHAR(100) NOT NULL,
    consequent_hashtag VARCHAR(100) NOT NULL,
    support_score NUMERIC(8, 6) NOT NULL,
    confidence_score NUMERIC(8, 6) NOT NULL,
    lift_score NUMERIC(8, 3) NOT NULL,
    platform VARCHAR(30),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_posts_platform
    ON posts(platform);

CREATE INDEX IF NOT EXISTS idx_posts_created_at
    ON posts(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_posts_platform_created_at
    ON posts(platform, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_posts_entity
    ON posts(entity);

CREATE INDEX IF NOT EXISTS idx_posts_hashtags
    ON posts USING GIN(hashtags);

CREATE INDEX IF NOT EXISTS idx_posts_mentions
    ON posts USING GIN(mentions);

CREATE INDEX IF NOT EXISTS idx_recommendations_antecedent
    ON hashtag_recommendations(antecedent_hashtag);

from app.config import Settings


def test_embedding_defaults():
    s = Settings(
        jwt_secret_key="test-secret-not-default",
        database_url="postgresql+asyncpg://x",
    )
    assert s.embedding_model == "text-embedding-v4"
    assert s.embedding_dim == 1024
    assert s.embedding_batch_size == 10
    assert s.embedding_concurrency == 5

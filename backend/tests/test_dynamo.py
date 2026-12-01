

def test_dynamo_client_has_short_timeouts() -> None:
    """Code review R12: not boto3's 60-second default."""
    from app.repo.dynamo import DynamoRepo
    from app.services.alerts import SCHEDULER_CONFIG

    c = DynamoRepo("t", "ap-southeast-1").client.meta.config
    assert c.read_timeout == 10 and c.connect_timeout == 3
    assert SCHEDULER_CONFIG.read_timeout == 5

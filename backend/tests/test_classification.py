"""Phase 4 tests for Feature Extraction, Complexity Classification, Persistence, and Benchmarks."""

from sqlalchemy import select

from app.classification.classifier import ComplexityClassifier
from app.classification.features import FeatureExtractor
from app.models.benchmark import RoutingBenchmarkDataset
from app.models.enums import ComplexityTier


def test_feature_extractor_captures_dimensions() -> None:
    extractor = FeatureExtractor()

    simple_feat = extractor.extract("What is 2+2?")
    assert simple_feat.word_count <= 5
    assert simple_feat.is_arithmetic_lookup is True
    assert simple_feat.output_complexity_label == "plain_text"

    med_feat = extractor.extract(
        "Extract vendor, date, and amount into strict JSON format from this receipt."
    )
    assert "extract" in med_feat.moderate_reasoning_cues
    assert "json" in med_feat.structured_output_cues
    assert med_feat.output_complexity_label == "structured"

    complex_feat = extractor.extract(
        "Design a fault-tolerant distributed banking architecture with multi-region active replication and audit trail."
    )
    assert "design" in complex_feat.complex_reasoning_cues
    assert "architecture" in complex_feat.code_arch_cues
    assert complex_feat.output_complexity_label == "code_or_architecture"


def test_complexity_classifier_tiers_contributions_and_explanations() -> None:
    clf = ComplexityClassifier()

    simple_res = clf.classify("Translate hello to Spanish")
    assert simple_res.tier == ComplexityTier.SIMPLE
    assert simple_res.tier.value == "simple"
    assert 0.0 <= simple_res.complexity_score < 0.35
    assert 0.5 <= simple_res.confidence_score <= 1.0
    assert "simple" in simple_res.explanation.lower()
    assert "reasoning_contribution" in simple_res.feature_contributions

    med_res = clf.classify(
        "Summarize quarterly revenue drivers and operational risks in 5 bullet points."
    )
    assert med_res.tier == ComplexityTier.MEDIUM
    assert med_res.tier.value == "medium"
    assert 0.35 <= med_res.complexity_score < 0.70

    complex_res = clf.classify(
        "Design a fault-tolerant banking architecture with strict idempotency guarantees and distributed consensus."
    )
    assert complex_res.tier == ComplexityTier.COMPLEX
    assert complex_res.tier.value == "complex"
    assert complex_res.complexity_score >= 0.70
    assert complex_res.feature_contributions["reasoning_contribution"] > 0
    assert complex_res.feature_contributions["output_complexity_contribution"] > 0


async def test_route_persists_feature_snapshots_and_contributions(client) -> None:
    resp = await client.post(
        "/api/v1/route",
        json={
            "query": "Extract customer name and total amount into JSON from this invoice."
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["classification"] == "medium"
    assert "features" in data["feature_values"]
    assert "contributions" in data["feature_values"]
    assert data["classification_reason"]

    art = data["artifacts"][0]
    assert art["classifier_output"]["tier"] == "medium"
    assert art["classifier_output"]["features"]["output_complexity_label"] == "structured"
    assert "output_complexity_contribution" in art["classifier_output"]["feature_contributions"]


async def test_classify_endpoint_and_classification_benchmark(client, db_session) -> None:
    # Standalone /classify endpoint
    cls_resp = await client.post(
        "/api/v1/classify",
        json={"query": "Design a scalable microservice architecture in Python with unit tests."},
    )
    assert cls_resp.status_code == 200
    cls_data = cls_resp.json()
    assert cls_data["tier"] == "complex"
    assert cls_data["complexity_score"] >= 0.70
    assert cls_data["feature_contributions"]["output_complexity_contribution"] > 0

    # Benchmark against seeded dataset
    ds = await db_session.scalar(
        select(RoutingBenchmarkDataset).where(
            RoutingBenchmarkDataset.dataset_name == "routing-core-suite"
        )
    )
    assert ds is not None

    bench_resp = await client.post(
        "/api/v1/classify/benchmark",
        json={"dataset_id": ds.dataset_id},
    )
    assert bench_resp.status_code == 200
    bench = bench_resp.json()
    assert bench["total_items"] == 5
    assert bench["accuracy_percent"] == 100.0
    assert bench["per_tier_accuracy"]["simple"] == 100.0
    assert bench["per_tier_accuracy"]["medium"] == 100.0
    assert bench["per_tier_accuracy"]["complex"] == 100.0
    assert bench["confusion_matrix"]["simple"]["simple"] == 2
    assert bench["confusion_matrix"]["medium"]["medium"] == 2
    assert bench["confusion_matrix"]["complex"]["complex"] == 1

    # Inline cases & error bounds
    inline_resp = await client.post(
        "/api/v1/classify/benchmark",
        json={
            "cases": [
                {"query": "What is 2+2?", "expected_complexity": "simple"},
                {"query": "Design a distributed consensus protocol.", "expected_complexity": "complex"},
            ]
        },
    )
    assert inline_resp.status_code == 200
    assert inline_resp.json()["accuracy_percent"] == 100.0

    assert (
        await client.post("/api/v1/classify/benchmark", json={"dataset_id": "missing"})
    ).status_code == 404
    assert (
        await client.post("/api/v1/classify/benchmark", json={"cases": []})
    ).status_code == 400

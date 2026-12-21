from evals.selection.caption_pairs import replay


def test_caption_scores_and_image_scores_on_the_same_pairs() -> None:
    result = replay()
    training = result["training"]
    dev = result["development"]
    assert (training["pairs"], training["annotated"]) == (4058, 5760)
    assert (dev["pairs"], dev["annotated"]) == (246, 3788)
    for name in ("visual", "caption", "content"):
        assert training[name]["both"]["repeats"] == 3526
        assert dev[name]["both"]["repeats"] == 98
        assert dev[name]["both"]["trips_with_comparisons"] == 38
        assert dev[name]["both"]["within_comparisons"] == 106
        assert dev[name]["both"]["within_ties"] == 0
    assert dev["visual"]["both"]["within_auc"] == 93 / 106
    assert dev["caption"]["both"]["within_auc"] == 82 / 106
    assert dev["content"]["both"]["within_auc"] == 81 / 106

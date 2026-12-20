from wdb_answer.passages import search
from wdb_process.embed import ReplayEmbedder, ReplayReranker
from wdb_store import gate
from wdb_store.models import Passage

Q = "When do octopus closures open?"


def test_search_reranks_what_the_store_finds_reading_each_passage_under_its_title(store):
    item = gate.receive("ana", content_hash="h", title="Octopus report", summary="Closures in Zanzibar.")
    store.add_item(item)
    store.add_passages(item.id, [Passage(rule_version=1, text=t, embedding=[1.0, 0.0])
                                 for t in ("Closures open after three months.", "Prices rose.")])
    gate.apply(store, item.id, "ready", by=None)
    prefix = "Octopus report\nClosures in Zanzibar.\n\n"
    reranker = ReplayReranker({(Q, prefix + "Closures open after three months."): 0.9,
                               (Q, prefix + "Prices rose."): 0.2})

    found, items = search(store, "ana", "mine", Q, ReplayEmbedder({Q: [1.0, 0.0]}), reranker, k=1)
    assert [(p.text, s) for p, s in found] == [("Closures open after three months.", 0.9)]
    assert items[item.id].title == "Octopus report"
    assert search(store, "bea", "both", Q, ReplayEmbedder({Q: [1.0, 0.0]}), reranker) == ([], {})

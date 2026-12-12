from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from core import storage, feedback, check_musthaves
from core.schemas import Brief, Product, MustHave


def test_twenty_concurrent_votes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    poll = storage.create_poll(Brief(intended_use="test"), Product(title="Jacket"))
    barrier = Barrier(20)
    def vote(i):
        barrier.wait(timeout=20)
        storage.add_comment(poll, str(i), "support", "", voter_id=str(i))
    with ThreadPoolExecutor(max_workers=20) as pool:
        list(pool.map(vote, range(20)))
    _, _, comments = storage.load_poll(poll)
    assert len(comments) == 20
    assert len({c.id for c in comments}) == 20
    assert {c.author for c in comments} == {str(i) for i in range(20)}


def test_private_result_and_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    poll = storage.create_poll(Brief(intended_use="test"), Product())
    private = storage.result_token_for_created_poll(poll)
    assert private != poll
    assert storage.poll_for_result(poll) is None
    assert storage.poll_for_result(private) == poll
    for _ in range(2):
        storage.add_comment(poll, "friend", "support", "", voter_id="same")
    assert len(storage.load_poll(poll)[2]) == 1
    assert storage.load_products(poll, include_comments=False)[2] == []


def test_preference_not_rejection(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    poll = storage.create_poll(Brief(intended_use="test"), [Product(), Product()])
    storage.add_comments(poll, "friend", [(0, "preference", "")], voter_id="a")
    comments = storage.load_products(poll)[2]
    assert len(comments) == 1
    assert feedback.vote_counts(comments)["against"] == 0
    assert feedback.vote_counts(comments)["preference"] == 1


def test_structured_reason_without_model(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    brief = Brief(intended_use="test", must_haves=[MustHave(id="m1", text="Has a hood")])
    poll = storage.create_poll(brief, Product())
    storage.add_comment(poll, "friend", "against", "", requirement_ids=["m1"])
    def unexpected(*args, **kwargs):
        raise AssertionError("Structured reason must not require an AI call")
    monkeypatch.setattr(feedback.llm, "call_json", unexpected)
    links = feedback.link_comments(brief, storage.load_poll(poll)[2])
    assert links[0].must_have_id == "m1"


def test_visual_cannot_verify_washing(monkeypatch):
    brief = Brief(intended_use="test", must_haves=[MustHave(id="m1", text="Machine washable")])
    product = Product(page_text="Dry clean only", visual_description="A jacket")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": "m1", "status": "met", "basis": "visual", "requirement_type": "subjective", "visual_evidence": "A jacket", "note": "Looks washable"}]})
    assert check_musthaves.check_must_haves(brief, product)[0].status != "met"


def test_observable_hood_from_photo(monkeypatch):
    brief = Brief(intended_use="test", must_haves=[MustHave(id="m1", text="Has a hood")])
    product = Product(visual_description="A jacket with a clearly visible hood.")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": "m1", "status": "met", "basis": "visual", "requirement_type": "observable", "visual_evidence": "clearly visible hood", "note": "A hood is clearly visible."}]})
    check = check_musthaves.check_must_haves(brief, product)[0]
    assert check.status == "met"
    assert check.basis == "visual"


def test_hidden_or_mixed_features_still_require_text(monkeypatch):
    requirements = ["Adjustable hood", "Has a hood and is waterproof", "Machine washable", "100% cotton", "Waterproof"]
    brief = Brief(intended_use="test", must_haves=[MustHave(id=str(i), text=t) for i,t in enumerate(requirements)])
    product = Product(visual_description="A jacket with a hood.")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": str(i), "status": "met", "basis": "visual", "requirement_type": "subjective", "visual_evidence": "A jacket with a hood", "note": "Looks right."} for i in range(len(requirements))]})
    assert all(c.status == "not_stated" for c in check_musthaves.check_must_haves(brief, product))


def test_unseen_hood_is_not_proof_of_absence(monkeypatch):
    brief = Brief(intended_use="test", must_haves=[MustHave(id="m1", text="Has a hood")])
    product = Product(visual_description="Front view only.")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": "m1", "status": "not_met", "basis": "visual", "requirement_type": "observable", "visual_evidence": "Front view only", "note": "No hood seen."}]})
    assert check_musthaves.check_must_haves(brief, product)[0].status == "not_stated"


def test_full_style_requirement_uses_visual_evidence(monkeypatch):
    requirements = ["An elegant style suitable for business casual outfits",
                    "Suitable for office wear", "A classic and polished look"]
    brief = Brief(intended_use="office", must_haves=[MustHave(id=str(i), text=t) for i,t in enumerate(requirements)])
    product = Product(visual_description="A tailored silhouette with a restrained design.")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": str(i), "status": "met", "basis": "visual",
                    "requirement_type": "subjective", "visual_evidence": "tailored silhouette", "note": "Tailored silhouette and restrained design."} for i in range(len(requirements))]})
    assert all(c.status == "met" and c.basis == "visual" for c in check_musthaves.check_must_haves(brief, product))


def test_style_does_not_bypass_hidden_requirements(monkeypatch):
    requirements = ["Elegant and machine washable", "Business casual and waterproof",
                    "Chic and comfortable", "Elegant 100% cotton", "Stylish and durable",
                    "Suitable for office wear and fits my laptop"]
    brief = Brief(intended_use="office", must_haves=[MustHave(id=str(i), text=t) for i,t in enumerate(requirements)])
    product = Product(visual_description="A jacket with a hood. A tailored silhouette.")
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": str(i), "status": "met", "basis": "visual",
                    "requirement_type": "subjective", "visual_evidence": "A jacket with a hood", "note": "Looks right."} for i in range(len(requirements))]})
    assert all(c.status == "not_stated" for c in check_musthaves.check_must_haves(brief, product))


def test_semantic_visual_natural_language(monkeypatch):
    requirements = ["A neutral color that is easy to match",
                    "A minimalist design without large visible logos",
                    "An elegant style suitable for business casual outfits"]
    brief = Brief(intended_use="office", must_haves=[MustHave(id=str(i), text=t) for i,t in enumerate(requirements)])
    product = Product(visual_description="Muted blue-gray knit, no large logos visible, classic crewneck silhouette.")
    quotes = ["Muted blue-gray knit", "no large logos visible", "classic crewneck silhouette"]
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
        "checks": [{"must_have_id": str(i), "status": "met", "basis": "visual",
                    "requirement_type": "subjective", "visual_evidence": q, "note": q}
                   for i,q in enumerate(quotes)]})
    assert all(c.status == "met" for c in check_musthaves.check_must_haves(brief, product))


def test_visual_quote_and_category_required(monkeypatch):
    brief = Brief(intended_use="office", must_haves=[MustHave(id="m1", text="Elegant")])
    product = Product(visual_description="A plain sweater.")
    for category, quote in [("subjective", "gold buttons"), ("unknown", "plain sweater"), ("mixed", "plain sweater")]:
        monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: {
            "checks": [{"must_have_id": "m1", "status": "met", "basis": "visual",
                        "requirement_type": category, "visual_evidence": quote, "note": "Looks elegant."}]})
        assert check_musthaves.check_must_haves(brief, product)[0].status == "not_stated"

def test_has_submitted_tracks_one_vote_per_voter(tmp_path, monkeypatch):
    from core import storage
    from core.schemas import Brief, Product
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    pid = storage.create_poll(Brief(intended_use="x"), Product(title="A"))
    assert not storage.has_submitted(pid, "browser-1")
    storage.add_comments(pid, "Ann", [(0, "support", "")], voter_id="browser-1")
    storage.add_comments(pid, "Ann again", [(0, "against", "")], voter_id="browser-1")
    assert storage.has_submitted(pid, "browser-1") and not storage.has_submitted(pid, "browser-2")
    assert storage.submission_count(pid) == 1

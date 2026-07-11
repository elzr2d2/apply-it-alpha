"""match_job() — through the public function, no I/O. Deterministic candidate ranking only;
the agent (not this script) makes the final call. Oracles are hand-picked jobs lists, independent
of the implementation's scoring internals."""
import match_job
from match_job import match_job as run


def job(id_, company, role):
    return {"id": id_, "company": company, "role": role}


ACME_QA = job("2026-01-01__acme__qa-engineer", "Acme", "QA Engineer")
ACME_SDET = job("2026-01-02__acme__sdet", "Acme", "SDET")
UMBRELLA_DEV = job("2026-01-03__umbrella-corp__backend-developer", "Umbrella Corp", "Backend Developer")


def test_exact_company_and_role_outranks_role_only_match():
    jobs = [ACME_QA, ACME_SDET]
    results = run(sender="jane@acme.example", subject="Re: your QA Engineer application",
                   body="Thanks for applying to the QA Engineer role at Acme.", jobs=jobs)
    assert results
    assert results[0].job_id == ACME_QA["id"]
    # both are candidates (same company) but the exact role match must rank first
    assert results[0].score > next(r.score for r in results if r.job_id == ACME_SDET["id"])


def test_unrelated_email_returns_empty():
    jobs = [ACME_QA, UMBRELLA_DEV]
    results = run(sender="newsletter@totallyunrelated.example",
                   subject="Your weekly newsletter",
                   body="Here are this week's top stories about gardening.", jobs=jobs)
    assert results == []


def test_company_in_sender_domain_matches():
    jobs = [UMBRELLA_DEV]
    results = run(sender="recruiting@umbrella-corp.example", subject="Update on your application",
                   body="We wanted to update you on your candidacy.", jobs=jobs)
    assert len(results) == 1
    assert results[0].job_id == UMBRELLA_DEV["id"]


def test_two_same_company_jobs_disambiguated_by_role_in_subject():
    jobs = [ACME_QA, ACME_SDET]
    results = run(sender="hr@acme.example", subject="Your SDET application at Acme",
                   body="We reviewed your SDET application.", jobs=jobs)
    assert results[0].job_id == ACME_SDET["id"]


def test_unicode_and_case_are_normalized_like_company_and_role():
    jobs = [job("2026-01-04__ubercorp__qa-engineer", "ÜberCorp", "QA Engineer")]
    results = run(sender="team@ubercorp.example", subject="ÜBERCORP QA ENGINEER — next steps",
                   body="Following up on your QA Engineer application.", jobs=jobs)
    assert results
    assert results[0].job_id == jobs[0]["id"]


def test_empty_jobs_list_returns_empty():
    assert run(sender="a@b.example", subject="s", body="b", jobs=[]) == []


def test_low_confidence_partial_word_overlap_does_not_over_match():
    # "Umbrella" the flower shop is not "Umbrella Corp" the employer; guard against loose substr hits
    jobs = [UMBRELLA_DEV]
    results = run(sender="orders@flowershop.example", subject="Your umbrella order shipped",
                   body="Your umbrella has shipped and will arrive Tuesday.", jobs=jobs)
    assert results == []


def test_results_are_sorted_descending_by_score():
    jobs = [ACME_QA, ACME_SDET, UMBRELLA_DEV]
    results = run(sender="hr@acme.example", subject="Acme QA Engineer and SDET roles",
                   body="Update on Acme QA Engineer and SDET candidacy.", jobs=jobs)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)

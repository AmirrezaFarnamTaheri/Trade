"""Bounded fact-footnote link and draft evidence witnesses, not semantic labels."""
from datetime import UTC, datetime
from hashlib import sha256

import pytest

from gym.adapters.financial_statement_xbrl import parse_instance
from gym.domain.financial_statements import FOOTNOTE_PROFILE, GAAP, PROFILE
from gym.services.financial_statements import review_financial_statements
from gym.services.research_observations import validate_evidence
from tests.test_financial_statement_xbrl import context, fact, instance

NOW = datetime(2026, 12, 10, tzinfo=UTC)
ROLE = 'http://www.xbrl.org/2003/role/'
ARCROLE = 'http://www.xbrl.org/2003/arcrole/fact-footnote'
TEXT = 'Cash includes restricted balances &amp; pledged collateral.'


def link(*, href='#assets', content=TEXT, arcrole=ARCROLE, arc_extra='', language='en', role=ROLE + 'link'):
    return (f'<link:footnoteLink xl:type="extended" xl:role="{role}">'
            f'<link:loc xl:type="locator" xl:href="{href}" xl:label="fact"/>'
            f'<link:footnote xl:type="resource" xl:label="note" xl:role="{ROLE}footnote" xml:lang="{language}">{content}</link:footnote>'
            f'<link:footnoteArc xl:type="arc" xl:arcrole="{arcrole}" xl:from="fact" xl:to="note" {arc_extra}/>'
            '</link:footnoteLink>')


def request(xml=None, *, display=True):
    xml = instance(fact(), extra=link()) if xml is None else xml
    return {'profile': FOOTNOTE_PROFILE, 'xml': xml, 'as_of': '2026-03-01T00:00:00Z',
            'document': {'uri':'urn:synthetic:footnotes', 'sha256':sha256(xml.encode()).hexdigest(),
                         'authority':'UNKNOWN', 'published_at':'2026-02-01T12:00:00Z', 'revision':0,
                         'supersedes_sha256':[], 'rights':{'status':'DECLARED_ALLOWED',
                         'uses':['RESEARCH_READ','DERIVE','STORE'] + (['DISPLAY'] if display else []),
                         'basis':'project-owned synthetic fixture','expires_at':None}},
            'entity':{'scheme':'urn:entity','identifier':'issuer-1'},
            'selections':[{'label':'assets','concept':'{' + GAAP + '}Assets','unit':'USD',
                           'context':{'basis':'INSTANT','start':'2025-12-31','end':'2025-12-31','dimensions':{}}}],
            'checks':[], 'adjustments':[], 'evidence_export':None, 'footnote_export':None}


def export_request(body):
    note, = parse_instance(body['xml'], include_footnotes=True)['footnotes']
    body['footnote_export'] = {'source_id':'issuer-filing','subject':'issuer-1',
        'calendar_boundary_convention':'UTC_SURROGATE_DECLARED', 'items':[{'selection':'assets',
        'fact_id':'assets','resource_ordinal':note['resource_ordinal'],'series':'assets-restriction-note','supersedes':[]}]}
    return body


def test_exact_link_and_context_and_legacy_profile():
    xml = instance(fact(), extra=link())
    legacy = parse_instance(xml)
    assert 'footnotes' not in legacy and legacy['unreviewed_links'][0]['status'] == 'FOOTNOTE_LINK_UNREVIEWED'
    parsed = parse_instance(xml, include_footnotes=True)
    row, = parsed['footnotes']
    assert row['fact_id'] == 'assets' and row['context_id'] == 'close'
    assert row['text'] == 'Cash includes restricted balances & pledged collateral.'
    assert row['text_sha256'] == sha256(row['text'].encode()).hexdigest()
    assert row['text_characters'] == len(row['text']) and row['language'] == 'en'
    assert row['link_ordinal'] < row['resource_ordinal'] < row['arc_ordinal']
    assert not parsed['unreviewed_links'] and not parsed['document_semantics_fully_reviewed']
    report = review_financial_statements(request(xml), now=NOW)
    assert report['reported']['assets']['value'] == '100'
    note, = report['footnote_review']['linked_notes']
    assert note['selected_labels'] == ['assets'] and note['text'] == row['text']
    assert not report['document_semantics_fully_reviewed'] and not report['funded_authority']
    assert report['profile'] == FOOTNOTE_PROFILE
    old = request(xml)
    old['profile'] = PROFILE
    old.pop('footnote_export')
    assert 'footnote_review' not in review_financial_statements(old, now=NOW)


@pytest.mark.parametrize('bad', [
    link(href='https://example.invalid/filing#assets'), link(href='#missing'),
    link(content='<custom:markup>restricted</custom:markup>'),
    link(arcrole='urn:unknown:arcrole'), link(arc_extra='use="prohibited"'),
    link(language=''), link(role='urn:unknown:role'),
    link().replace('xl:to="note"','xl:to="missing"'),
    link().replace('xl:label="note"','xl:label="fact"'),
    link().replace('</link:footnoteLink>', '<link:loc xl:type="locator" xl:href="#assets" xl:label="orphan"/></link:footnoteLink>'),
    link(content='x'*2001),
])
def test_unsupported_links_withhold_documentary_output_without_promoting_numeric_review(bad):
    report = review_financial_statements(request(instance(fact(), extra=bad)), now=NOW)
    assert report['reported']['assets']['value'] == '100'
    assert report['footnote_review']['status'] == 'INCOMPLETE_LINK_REVIEW'
    assert not report['footnote_review']['linked_notes']
    assert report['extraction']['unreviewed_links'][0]['status'] == 'FOOTNOTE_LINK_UNSUPPORTED'
    assert not report['document_semantics_fully_reviewed']


def test_no_documentary_text_display_without_declared_rights():
    report = review_financial_statements(request(display=False), now=NOW)
    row, = report['footnote_review']['linked_notes']
    assert row['text'] is None and row['text_sha256']
    assert not report['footnote_review']['display_rights_declared']
    refused = review_financial_statements(export_request(request(display=False)), now=NOW)
    assert refused['status'] == 'UNAVAILABLE' and refused['reason'] == 'FOOTNOTE_EXPORT_RIGHTS_UNAVAILABLE'


def test_draft_evidence_requires_exact_selected_fact_and_note_locator():
    body = export_request(request())
    report = review_financial_statements(body, now=NOW)
    result = report['footnote_evidence_export']
    assert result['status'] == 'DRAFT_DECLARED' and not result['ingested']
    observation, = result['observations']
    assert observation['kind'] == 'NEWS' and observation['unit'] == 'text'
    assert observation['evidence']['document']['sha256'] == body['document']['sha256']
    assert observation['evidence']['reporting_context']['period_end'] == '2026-01-01T00:00:00+00:00'
    assert observation['value'] == 'Cash includes restricted balances & pledged collateral.'
    validated, context_id = validate_evidence(observation)
    assert validated['measure']['kind'] == 'TEXT' and len(context_id) == 64
    for key, value in [('fact_id','other'), ('resource_ordinal', 9999), ('selection','missing')]:
        changed = export_request(request())
        changed['footnote_export']['items'][0][key] = value
        result = review_financial_statements(changed, now=NOW)
        assert result['status'] == 'UNAVAILABLE' and result['reason'] == 'EXACT_FOOTNOTE_LINK_NOT_FOUND'


def test_unsupported_link_could_override_semantics_and_blocks_all_drafts():
    body = export_request(request())
    body['xml'] = body['xml'].replace('</x:xbrl>', link(arc_extra='use="prohibited"') + '</x:xbrl>')
    body['document']['sha256'] = sha256(body['xml'].encode()).hexdigest()
    result = review_financial_statements(body, now=NOW)
    assert result['status'] == 'UNAVAILABLE' and result['reason'] == 'FOOTNOTE_LINK_REVIEW_INCOMPLETE'


def test_no_link_to_foreign_or_unselected_fact_in_draft():
    xml = instance(fact(), fact(identifier='foreign', ctx='foreign-context'), contexts=context()+context('foreign-context',entity='other'), extra=link(href='#foreign'))
    body = request(xml)
    note, = parse_instance(xml, include_footnotes=True)['footnotes']
    body['footnote_export'] = {'source_id':'issuer-filing','subject':'issuer-1',
        'calendar_boundary_convention':'UTC_SURROGATE_DECLARED','items':[{'selection':'assets','fact_id':'foreign',
        'resource_ordinal':note['resource_ordinal'],'series':'note','supersedes':[]}]}
    result = review_financial_statements(body, now=NOW)
    assert result['status'] == 'UNAVAILABLE' and result['reason'] == 'EXACT_FOOTNOTE_LINK_NOT_FOUND'


def test_duplicate_local_target_ids_are_not_silently_disambiguated():
    xml = instance(fact(), extra=link().replace('xl:label="note"','id="assets" xl:label="note"'))
    result = review_financial_statements(request(xml), now=NOW)
    assert result['footnote_review']['status'] == 'INCOMPLETE_LINK_REVIEW'

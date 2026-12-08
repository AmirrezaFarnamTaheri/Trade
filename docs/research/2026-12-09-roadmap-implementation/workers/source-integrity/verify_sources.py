"""Read-only digest reconciliation for the five supplied research sources."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

FILES = (
    "23-final-save-receipts.json", "TradingGYM-Investigation-Registers.xlsx", "30-final-questions.md",
    "TradingGYM-Autonomous-Financial-Intelligence-Report.md", "TradingGYM-Executive-Decision-Brief.pdf",
)


def sha(content):
    return hashlib.sha256(content).hexdigest()


def verify(inputs, repo):
    receipt = json.loads((inputs / FILES[0]).read_text())
    expected = {row["file"]: row for row in receipt["post_save_integrity"]}
    attachments = []
    for name in FILES:
        path = inputs / name
        data = path.read_bytes()
        comparison = expected.get(name)
        attachments.append({"file_name": name, "source_path": str(path), "bytes": len(data), "sha256": sha(data),
                            "receipt_sha256": comparison["sha256"] if comparison else None,
                            "library_file_id": comparison["library_file_id"] if comparison else None,
                            "comparison": "MATCH" if comparison and sha(data) == comparison["sha256"] else "DIFFERENT_REPRESENTATION" if comparison else "NO_INDEPENDENT_EXPECTED_DIGEST"})
    relative = Path("docs/research/2026-12-08-complete-investigation")
    archive_path = repo / relative / "archives/TradingGYM-Complete-Research-and-Reproducibility.zip"
    archive_bytes = archive_path.read_bytes()
    with zipfile.ZipFile(archive_path) as archive:
        manifest_bytes = archive.read("S-artifact-manifest.json")
        manifest = json.loads(manifest_bytes)
        mismatches = []
        for row in manifest["records"]:
            data = archive.read(row["path"])
            if len(data) != row["bytes"] or sha(data) != row["sha256"]:
                mismatches.append(row["path"])
        original = archive.read(FILES[-1])
        uploaded = (inputs / FILES[-1]).read_bytes()
        available_copy = (repo / relative / "autonomous-finance" / FILES[-1]).read_bytes()
        archive_record = {"path": str(relative / "archives" / archive_path.name), "bytes": len(archive_bytes), "sha256": sha(archive_bytes),
                          "receipt_sha256_match": sha(archive_bytes) == receipt["outer_archive_receipt"]["sha256"],
                          "members": len(archive.infolist()), "crc_failure": archive.testzip(),
                          "manifest_sha256": sha(manifest_bytes), "manifest_receipt_sha256_match": sha(manifest_bytes) == receipt["outer_archive_receipt"]["manifest_sha256"],
                          "manifest_records_verified": len(manifest["records"]), "manifest_mismatches": mismatches,
                          "manifest_payload_bytes": sum(row["bytes"] for row in manifest["records"]),
                          "manifest_file_bytes": len(manifest_bytes), "all_member_uncompressed_bytes": sum(row.file_size for row in archive.infolist())}
    pdf = {"receipt_pdf_sha256": sha(original), "receipt_digest_matches_recovered_pdf": sha(original) == expected[FILES[-1]]["sha256"],
           "recovered_pdf_bytes": len(original), "available_repo_copy_identical": original == available_copy,
           "uploaded_pdf_bytes": len(uploaded), "uploaded_pdf_sha256": sha(uploaded),
           "entire_original_is_exact_prefix_of_upload": uploaded.startswith(original), "suffix_bytes": len(uploaded) - len(original),
           "suffix_sha256": sha(uploaded[len(original):]), "signature_trust": "NOT_VERIFIED", "augmentation_actor": "NOT_ESTABLISHED"}
    assert not mismatches and archive_record["receipt_sha256_match"] and archive_record["manifest_receipt_sha256_match"]
    assert pdf["receipt_digest_matches_recovered_pdf"] and pdf["available_repo_copy_identical"] and pdf["entire_original_is_exact_prefix_of_upload"]
    return {"schema_version": 1, "attachments": attachments, "archive_verification": archive_record,
            "executive_pdf_reconciliation": pdf, "originals_modified": False,
            "scope": "Exact byte identities and original-prefix reconciliation. See pdf-comparison.json for independently extracted text, decoded page streams and raster comparison; cryptographic provenance trust is not established."}


if __name__ == "__main__":
    result = verify(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(result, indent=2))

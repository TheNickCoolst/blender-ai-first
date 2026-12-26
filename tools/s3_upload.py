"""Zero-dependency S3 / Cloudflare R2 upload hook using AWS Signature V4 (Idea 308).

    python3 tools/s3_upload.py out/film.mp4 --bucket my-renders --endpoint https://... --dry-run

Reads credentials from --access-key/--secret-key or env vars:
  AWS_ACCESS_KEY_ID / S3_ACCESS_KEY_ID
  AWS_SECRET_ACCESS_KEY / S3_SECRET_ACCESS_KEY

Python 3.8+ compatible, stdlib only.
"""
import argparse
import datetime
import hashlib
import hmac
import json
import os
import sys
import urllib.parse
import urllib.request


def _sign(key, msg):
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def build_signed_put(filepath, bucket, key, endpoint, region, access_key, secret_key, now=None):
    """Build URL and AWS SigV4 headers for an HTTP PUT object upload."""
    with open(filepath, "rb") as fh:
        payload = fh.read()
    dt = now or datetime.datetime.now(datetime.timezone.utc)
    amz_date = dt.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = dt.strftime("%Y%m%d")

    parsed = urllib.parse.urlparse(endpoint.rstrip("/"))
    host = parsed.netloc
    clean_key = key.lstrip("/")
    canonical_uri = "/{}/{}".format(bucket.strip("/"), urllib.parse.quote(clean_key, safe="/"))
    url = "{}://{}{}".format(parsed.scheme or "https", host, canonical_uri)

    payload_hash = hashlib.sha256(payload).hexdigest()
    canonical_headers = (
        "host:{}\n"
        "x-amz-content-sha256:{}\n"
        "x-amz-date:{}\n"
    ).format(host, payload_hash, amz_date)
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical_req = "\n".join([
        "PUT", canonical_uri, "", canonical_headers, signed_headers, payload_hash
    ])
    scope = "{}/{}/s3/aws4_request".format(date_stamp, region)
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256",
        amz_date,
        scope,
        hashlib.sha256(canonical_req.encode("utf-8")).hexdigest(),
    ])

    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, "s3")
    k_signing = _sign(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth = "AWS4-HMAC-SHA256 Credential={}/{}, SignedHeaders={}, Signature={}".format(
        access_key, scope, signed_headers, signature
    )
    headers = {
        "Host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": auth,
        "Content-Length": str(len(payload)),
    }
    return url, headers, payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="Upload a rendered artifact to S3 or Cloudflare R2.")
    parser.add_argument("file", help="local file to upload")
    parser.add_argument("--bucket", required=True, help="target bucket name")
    parser.add_argument("--key", default="", help="object key (default: basename of file)")
    parser.add_argument("--endpoint", default=os.environ.get("S3_ENDPOINT", "https://s3.amazonaws.com"))
    parser.add_argument("--region", default=os.environ.get("S3_REGION", "auto"))
    parser.add_argument("--access-key", default=os.environ.get("S3_ACCESS_KEY_ID") or os.environ.get("AWS_ACCESS_KEY_ID", ""))
    parser.add_argument("--secret-key", default=os.environ.get("S3_SECRET_ACCESS_KEY") or os.environ.get("AWS_SECRET_ACCESS_KEY", ""))
    parser.add_argument("--dry-run", action="store_true", help="sign and print request without uploading")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.file):
        print("File not found: {}".format(args.file), file=sys.stderr)
        return 1
    if not args.access_key or not args.secret_key:
        print("Missing S3 credentials (--access-key/--secret-key or env vars)", file=sys.stderr)
        return 2

    key = args.key or os.path.basename(args.file)
    url, headers, payload = build_signed_put(
        args.file, args.bucket, key, args.endpoint, args.region, args.access_key, args.secret_key
    )
    if args.dry_run:
        safe_headers = {k: ("<redacted>" if k == "Authorization" else v) for k, v in headers.items()}
        print(json.dumps({"dry_run": True, "url": url, "bytes": len(payload), "headers": safe_headers}, indent=2))
        return 0

    req = urllib.request.Request(url, data=payload, headers=headers, method="PUT")
    with urllib.request.urlopen(req, timeout=120) as resp:
        print(json.dumps({"uploaded": True, "url": url, "status": resp.status, "bytes": len(payload)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

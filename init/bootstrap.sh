#!/bin/bash
set -e

until mc alias set drama http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"; do
    sleep 2
done

mc mb --ignore-existing "drama/$MINIO_BUCKET_ASSETS"
mc mb --ignore-existing "drama/$MINIO_BUCKET_OUTPUT"
mc anonymous set download "drama/$MINIO_BUCKET_ASSETS"

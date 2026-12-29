STARTER_SPEC: dict = {
    "datathor": "1",
    "name": "demo",
    "base_path": "/api/v1",
    "auth": {"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800},
    "entities": [
        {
            "name": "vendor",
            "id_field": "id",
            "id_format": "slug:vendor",
            "count": 25,
            "fields": {
                "id": "string",
                "name": "company_name",
                "email": "email",
                "country": "country_code",
                "status": {"enum": ["ACTIVE", "INACTIVE"], "unconfirmed": True},
            },
        },
        {
            "name": "invoice",
            "id_field": "invoiceId",
            "id_format": "slug:inv",
            "count": 200,
            "fields": {
                "invoiceId": "string",
                "vendorId": {"ref": "vendor.id"},
                "amount": {"decimal": 2, "min": 10, "max": 5000},
                "currency": "currency_code",
                "issuedAt": "iso_datetime",
            },
        },
    ],
    "endpoints": [
        {
            "path": "/vendors",
            "entity": "vendor",
            "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor", "total": "totalCount"},
            "pagination": {"style": "cursor", "param": "page-cursor", "size_param": "page-size", "default_size": 100},
        },
        {
            "path": "/invoices",
            "entity": "invoice",
            "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor"},
            "pagination": {"style": "cursor", "param": "page-cursor", "size_param": "page-size"},
        },
        {"path": "/invoices/{invoiceId}", "entity": "invoice", "single": True},
    ],
}

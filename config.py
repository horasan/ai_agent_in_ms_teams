#!/usr/bin/env python3
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import os


class DefaultConfig:
    """ Bot Configuration """

    # Server port
    PORT = int(os.environ.get("PORT", 3978))

    # Microsoft App Registration
    APP_ID = os.environ.get("MicrosoftAppId", "")
    APP_PASSWORD = os.environ.get("MicrosoftAppPassword", "")

    # Optional: Teams / Azure AD settings
    APP_TYPE = os.environ.get("MicrosoftAppType", "")
    APP_TENANTID = os.environ.get("MicrosoftAppTenantId", "")

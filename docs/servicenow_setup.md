# ServiceNow Developer Instance Setup

The demo writes procurement decisions and proof files to a real ServiceNow
instance. A live Zurich-release Personal Developer Instance (PDI) is already
provisioned at `https://dev204727.service-now.com`.

## Using the Existing Instance

### 1. Set Credentials

The simplest approach is to add them to the `.env` file in the project root
(already in `.gitignore` — never committed):

```bash
# .env
SNOW_INSTANCE=https://dev204727.service-now.com
SNOW_USER=admin
SNOW_PASSWORD=your_password
```

Alternatively, export them in your shell (these take precedence over `.env`):

```bash
export SNOW_INSTANCE=https://dev204727.service-now.com
export SNOW_USER=admin
export SNOW_PASSWORD='your_password'
```

### 2. Verify Connectivity

```bash
python3 scripts/verify_snow.py
```

Expected output:
```
ServiceNow Developer Instance — Connectivity Check
=======================================================
  [ OK ] SNOW_INSTANCE = https://dev204727.service-now.com
  [ OK ] SNOW_USER = admin
  [ OK ] SNOW_PASSWORD = ****

Testing API connectivity...
  [ OK ] Connected to https://dev204727.service-now.com
  [ OK ] Authenticated as: survey.user

ServiceNow instance is ready for procurement demo.
```

### 3. Run the Demo

```bash
# Scenario mode with ServiceNow
python3 -m python.orchestrator --scenario 0 --snow --prove

# Quote mode with ServiceNow
python3 -m python.orchestrator --quote sample_quotes/quote_atlassian.txt \
    --dept engineering --snow --prove
```

Records are created as `sc_req_item` entries. You can view them at:
`https://dev204727.service-now.com/nav_to.do?uri=sc_req_item_list.do`

---

## Provisioning a New Instance

If you need a fresh instance instead of the existing dev204727:

### 1. Create a Developer Account

1. Go to [developer.servicenow.com](https://developer.servicenow.com)
2. Click **Sign Up** and create a free account
3. Verify your email address

### 2. Request a Personal Developer Instance (PDI)

1. Log in to the developer portal
2. Navigate to **Manage** → **Instance**
3. Click **Request Instance**
4. Select the latest release (e.g., Zurich or later)
5. Wait for provisioning
6. Note your instance URL and admin credentials

### 3. Update Config

Update the `.env` file in the project root:

```bash
# .env
SNOW_INSTANCE=https://devNNNNN.service-now.com
SNOW_USER=admin
SNOW_PASSWORD=new_password
```

Or export them in your shell (takes precedence over `.env`):

```bash
export SNOW_INSTANCE=https://devNNNNN.service-now.com
export SNOW_USER=admin
export SNOW_PASSWORD='new_password'
```

Credentials are loaded from `.env` by `python/config.py` at import time.
Set the three `SNOW_*` variables and restart.

---

## Troubleshooting

### Instance is hibernating
PDIs hibernate after periods of inactivity. To wake it:
1. Go to [developer.servicenow.com](https://developer.servicenow.com)
2. Click **Manage** → **Instance**
3. Click **Wake Instance**
4. Wait 1-2 minutes

### Authentication failures
- Ensure you're using the admin credentials provided when the instance was created
- If you've changed the admin password in ServiceNow, use the new password
- Check that the instance URL includes `https://` and no trailing slash

### Connection timeouts
- Verify the instance URL is correct
- Check your network/firewall settings
- Ensure the instance is awake (see above)

### Missing `requests` library
```bash
pip install requests
```

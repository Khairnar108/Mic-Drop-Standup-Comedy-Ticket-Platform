# Mic Drop — Standup Comedy Ticket Platform

A simple Flask app for browsing standup shows, booking seats, and getting a
ticket. Built to be deployed on AWS behind an Application Load Balancer with
an Auto Scaling Group, so it survives a traffic spike without crashing.

---

## 1. What's in this project

```
standup-tickets/
├── app.py                  # Flask app: routes + SQLite data layer
├── requirements.txt        # Flask + gunicorn
├── templates/              # Jinja2 pages (home, show detail, booking, ticket)
├── static/css/style.css    # Comedy-club themed styling
└── deploy/
    ├── mic-drop.service     # systemd unit so the app runs as a service
    └── user_data.sh         # EC2 bootstrap script (Launch Template)
```

**Pages:**
- `/` — home page, grid of upcoming shows
- `/show/<id>` — show detail
- `/show/<id>/book` — booking form (name, email, seats)
- `/confirmation/<booking_id>` — ticket stub with booking ID
- `/health` — health check endpoint (used by the ALB target group)

---

## 2. Run it locally first

```bash
cd standup-tickets
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python3 app.py
```

Open `http://localhost:5000`. A `tickets.db` SQLite file is created
automatically with 4 sample shows the first time you run it.

⚠️ **Important limitation to know before deploying:** SQLite stores data in a
local file. If you run this app on more than one EC2 instance (which is the
whole point of Auto Scaling), each instance gets its **own separate**
`tickets.db` — bookings made on one instance won't show seat counts on
another. For a class project / demo this is usually fine. If you want it to
be fully correct at scale, swap SQLite for **Amazon RDS** (see step 9).

---

## 3. Architecture you're building

```
                         Internet
                             │
                    ┌────────▼────────┐
                    │   Application    │
                    │  Load Balancer   │  (public subnets, ports 80/443)
                    └───┬─────────┬────┘
                        │         │
                ┌───────▼──┐  ┌───▼──────┐
                │ EC2 #1   │  │ EC2 #2   │   ← Auto Scaling Group
                │ Flask app│  │ Flask app│     (adds/removes instances
                │ :8000    │  │ :8000    │      based on load)
                └──────────┘  └──────────┘
                        │
              Security Groups control:
              - ALB SG: allow 80/443 from internet
              - EC2 SG: allow 8000 only from ALB SG
```

---

## 4. Package the app for deployment

Zip it up and upload to an S3 bucket (the `user_data.sh` script pulls it
from there when a new instance launches):

```bash
cd standup-tickets
zip -r ../standup-tickets.zip . -x "venv/*" "*.db" "__pycache__/*"
aws s3 mb s3://YOUR-BUCKET-NAME          # if you don't have one yet
aws s3 cp ../standup-tickets.zip s3://YOUR-BUCKET-NAME/
```

Then edit `deploy/user_data.sh` and replace `YOUR-BUCKET-NAME` with your
actual bucket name, and re-upload it (or paste it directly into the Launch
Template in step 6).

---

## 5. Create the Security Groups

**ALB Security Group** (`sg-alb`)
- Inbound: HTTP 80 from `0.0.0.0/0` (and HTTPS 443 if you add a certificate)
- Outbound: all traffic

**EC2 Security Group** (`sg-app`)
- Inbound: custom TCP 8000, **source = the ALB security group** (not the
  internet — instances should only be reachable through the load balancer)
- Outbound: all traffic (so it can reach S3, package repos, etc.)

This is the key rule: the internet never talks to EC2 directly, only to the
ALB, which forwards to EC2 on port 8000.

---

## 6. Create a Launch Template (EC2)

1. EC2 Console → **Launch Templates** → Create launch template
2. AMI: Amazon Linux 2023
3. Instance type: `t3.micro` (fine for a demo)
4. Key pair: pick or create one (for SSH access if you need to debug)
5. Security group: `sg-app`
6. IAM instance profile: attach a role with `AmazonS3ReadOnlyAccess` (so the
   instance can download the zip from S3)
7. Advanced details → **User data**: paste the contents of
   `deploy/user_data.sh`
8. Save the launch template

---

## 7. Create the Target Group + Application Load Balancer

**Target group:**
1. EC2 Console → Target Groups → Create target group
2. Target type: Instances
3. Protocol: HTTP, Port: `8000`
4. Health check path: `/health`
5. VPC: your VPC

**Load balancer:**
1. EC2 Console → Load Balancers → Create → **Application Load Balancer**
2. Scheme: internet-facing
3. Subnets: at least 2 public subnets in different Availability Zones
4. Security group: `sg-alb`
5. Listener: HTTP 80 → forward to the target group you just created

---

## 8. Create the Auto Scaling Group

1. EC2 Console → Auto Scaling Groups → Create
2. Launch template: the one from step 6
3. VPC + subnets: same subnets as the ALB
4. Attach to the existing load balancer's target group (from step 7)
5. Health checks: enable **ELB health checks** (not just EC2 status checks)
6. Group size:
   - Desired: 2
   - Minimum: 2
   - Maximum: 4 (or whatever ceiling makes sense)
7. Scaling policy: **Target tracking** on `Average CPU Utilization`, target
   value ~50%. When CPU rises (e.g., ticket rush for a popular show), the ASG
   launches more instances automatically; when it falls, it scales back in.

---

## 9. Test it

1. Copy the ALB's DNS name (EC2 Console → Load Balancers)
2. Open it in a browser — you should see the Mic Drop home page
3. Terminate one EC2 instance manually and watch the ASG replace it
4. Optional load test to see scaling kick in:
   ```bash
   # from any machine, hits the ALB repeatedly
   ab -n 5000 -c 100 http://YOUR-ALB-DNS-NAME/
   ```
5. Watch EC2 → Auto Scaling Groups → Activity tab for scale-out events

---

## 10. Going from "demo" to "production-correct" (optional next step)

The one real gap in this simple version is SQLite not being shared across
instances. To fix it properly:

1. Create an **Amazon RDS** instance (MySQL or PostgreSQL, `db.t3.micro`)
2. Put it in private subnets, with a security group that only allows
   inbound 3306/5432 from `sg-app`
3. Swap `sqlite3` in `app.py` for a library like `pymysql` or `psycopg2`,
   pointing at the RDS endpoint (store the endpoint/credentials in
   environment variables or AWS Secrets Manager, not in code)
4. Now every EC2 instance reads/writes the same database, so seat counts
   stay correct no matter how many instances are running

That's the only structural change needed — the Flask routes, templates, and
AWS setup (ALB + ASG + security groups) all stay exactly the same.


<img width="1365" height="767" alt="Screenshot 2026-07-17 021453" src="https://github.com/user-attachments/assets/ca6b8e9e-e9bd-4dd7-828e-17c80647f151" />
<br>
<img width="1365" height="762" alt="Screenshot 2026-07-17 021506" src="https://github.com/user-attachments/assets/66e7b816-ea0f-4636-99c2-945faf067283" />
<br>
<img width="1365" height="767" alt="Screenshot 2026-07-17 021519" src="https://github.com/user-attachments/assets/c4c0f7e2-879a-4b93-913f-bca75b85f940" />
<br>
<img width="1363" height="767" alt="Screenshot 2026-07-17 021536" src="https://github.com/user-attachments/assets/0abebcf1-49e7-4b61-9ced-53ca7672c056" />
<br>
<img width="1365" height="758" alt="Screenshot 2026-07-17 021555" src="https://github.com/user-attachments/assets/31b79079-1bab-4966-891b-791d76d77b40" />
<br>
<img width="1365" height="767" alt="Screenshot 2026-07-17 022453" src="https://github.com/user-attachments/assets/81798cf9-2c89-4ad6-a73a-b0a5942c67a1" />
<br>
<img width="1363" height="767" alt="Screenshot 2026-07-17 022522" src="https://github.com/user-attachments/assets/eda4bb9c-b380-4f2c-8e20-8491de9093b1" />
<br>
<img width="1365" height="767" alt="Screenshot 2026-07-17 022555" src="https://github.com/user-attachments/assets/0ebc443c-a84c-4bcb-973d-2ad6c1678a53" />
<br>
<img width="1365" height="767" alt="Screenshot 2026-07-17 021708" src="https://github.com/user-attachments/assets/e886562a-fbd0-41ae-949c-f62a33d5dad9" />

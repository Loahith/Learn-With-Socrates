"""Automated tests for Registration OTP and Forgot Password OTP flows."""
import sys
import os
import secrets

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set environment
os.environ["FLASK_DEBUG"] = "1"
os.environ["SMTP_SERVER"] = ""  # Use dev fallback during automated unit tests

from app import create_app
from app.db import col, one

app = create_app()
app.config["MAIL_SERVER"] = ""
app.config["BREVO_API_KEY"] = ""
app.config["RESEND_API_KEY"] = ""
app.config["EMAIL_WEBHOOK_URL"] = ""
client = app.test_client()


def run_tests():
    print("========================================")
    print("Testing Registration & Forgot-Password OTP Flows")
    print("========================================")

    test_email = f"test_user_{secrets.token_hex(4)}@example.com"
    old_pw = "OldPassword123"
    new_pw = "NewPassword456"

    # 1. Registration without OTP must fail
    no_otp_res = client.post("/api/auth/register", json={
        "name": "Test OTP User",
        "email": test_email,
        "password": old_pw,
    })
    assert no_otp_res.status_code == 400, f"Expected 400 without OTP, got {no_otp_res.status_code}"
    print("✓ Test 1: Registration without OTP rejected with 400")

    # 2. Send registration OTP with invalid email must fail
    bad_send = client.post("/api/auth/register/send-otp", json={"email": "invalid-email"})
    assert bad_send.status_code == 400
    print("✓ Test 2: Registration send-otp rejects invalid email with 400")

    # 3. Send registration OTP for valid email
    send_res = client.post("/api/auth/register/send-otp", json={
        "name": "Test OTP User",
        "email": test_email,
        "password": old_pw,
    })
    assert send_res.status_code == 200, f"Expected 200, got {send_res.status_code}: {send_res.json}"
    reg_otp = send_res.json.get("dev_otp")
    assert reg_otp and len(reg_otp) == 6 and reg_otp.isdigit(), f"Expected 6-digit OTP, got {reg_otp}"
    print(f"✓ Test 3: Registration OTP generated: {reg_otp}")

    # 4. Registration with wrong OTP must fail
    bad_reg = client.post("/api/auth/register", json={
        "name": "Test OTP User",
        "email": test_email,
        "password": old_pw,
        "otp": "000000",
    })
    assert bad_reg.status_code == 400, f"Expected 400 for wrong registration OTP, got {bad_reg.status_code}"
    print("✓ Test 4: Registration with wrong OTP rejected with 400")

    # 5. Registration with valid OTP succeeds
    reg_res = client.post("/api/auth/register", json={
        "name": "Test OTP User",
        "email": test_email,
        "password": old_pw,
        "otp": reg_otp,
    })
    assert reg_res.status_code == 201, f"Failed to register test user: {reg_res.json}"
    assert reg_res.json.get("token"), "JWT token missing from registration response"
    print(f"✓ Test 5: Registered verified user: {test_email}")

    # 6. Sending registration OTP for already-registered email returns 409
    dup_send = client.post("/api/auth/register/send-otp", json={
        "name": "Test OTP User",
        "email": test_email,
        "password": old_pw,
    })
    assert dup_send.status_code == 409, f"Expected 409 for duplicate email, got {dup_send.status_code}"
    print("✓ Test 6: Registration send-otp rejects existing user with 409")

    # 7. Forgot password: invalid email rejected
    res = client.post("/api/auth/forgot-password", json={"email": "not-an-email"})
    assert res.status_code == 400, f"Expected 400 for bad email, got {res.status_code}"
    print("✓ Test 7: Forgot-password rejects invalid email with 400")

    # 8. Forgot password: non-existent email rejected with 404
    res = client.post("/api/auth/forgot-password", json={"email": "sgsmhdjfj@gmail.com"})
    assert res.status_code == 404, f"Expected 404 for unregistered email, got {res.status_code}"
    assert "dev_otp" not in (res.json or {})
    print("✓ Test 8: Forgot-password rejects unregistered email with 404")

    # 9. Request forgot-password OTP for registered user
    forgot_res = client.post("/api/auth/forgot-password", json={"email": test_email})
    assert forgot_res.status_code == 200, f"Expected 200, got {forgot_res.status_code}: {forgot_res.json}"
    otp = forgot_res.json.get("dev_otp")
    assert otp and len(otp) == 6 and otp.isdigit()
    otp_doc = one("password_reset_otps", {"email": test_email, "used": False})
    assert otp_doc is not None
    print(f"✓ Test 9: Forgot-password generated 6-digit OTP: {otp}")

    # 10. Verify incorrect and correct OTP
    bad_verify = client.post("/api/auth/verify-otp", json={"email": test_email, "otp": "000000"})
    assert bad_verify.status_code == 400
    good_verify = client.post("/api/auth/verify-otp", json={"email": test_email, "otp": otp})
    assert good_verify.status_code == 200 and good_verify.json.get("valid") is True
    print("✓ Test 10: OTP verification rejected wrong code and accepted valid code")

    # 11. Reset password, prevent replay, verify old vs new login
    reset_res = client.post("/api/auth/reset-password", json={
        "email": test_email,
        "otp": otp,
        "password": new_pw,
    })
    assert reset_res.status_code == 200
    replay_res = client.post("/api/auth/reset-password", json={
        "email": test_email,
        "otp": otp,
        "password": "AnotherPassword789",
    })
    assert replay_res.status_code == 400
    old_login = client.post("/api/auth/login", json={"email": test_email, "password": old_pw})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"email": test_email, "password": new_pw})
    assert new_login.status_code == 200 and "token" in new_login.json
    print("✓ Test 11: Password reset, replay protection, and login verified")

    # 12. Production mode without SMTP must never leak dev_otp
    prev_debug = app.debug
    app.debug = False
    try:
        prod_send = client.post("/api/auth/register/send-otp", json={
            "name": "Prod Test",
            "email": f"prod_{secrets.token_hex(4)}@example.com",
            "password": old_pw,
        })
        assert prod_send.status_code == 503, f"Expected 503 when SMTP unconfigured in prod, got {prod_send.status_code}"
        assert "dev_otp" not in (prod_send.json or {})
        prod_forgot = client.post("/api/auth/forgot-password", json={"email": test_email})
        assert prod_forgot.status_code == 503, f"Expected 503 when SMTP unconfigured in prod, got {prod_forgot.status_code}"
        assert "dev_otp" not in (prod_forgot.json or {})
        print("✓ Test 12: Production mode without SMTP returns 503 and never exposes dev_otp")
    finally:
        app.debug = prev_debug

    # 13. Mocked Brevo & Webhook HTTPS API email delivery check
    from unittest.mock import patch, MagicMock
    app.config["BREVO_API_KEY"] = "xkeysib-test-mock-key"
    try:
        with patch("app.services.email.requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=201, text='{"messageId":"123"}')
            brevo_res = client.post("/api/auth/forgot-password", json={"email": test_email})
            assert brevo_res.status_code == 200, f"Expected 200 with Brevo mock, got {brevo_res.status_code}: {brevo_res.json}"
            assert brevo_res.json.get("email_sent") is True
            assert "dev_otp" not in brevo_res.json
            assert mock_post.called and "api.brevo.com" in mock_post.call_args[0][0]
            print("✓ Test 13a: HTTPS Brevo API email delivery verified (port 443, no dev_otp)")
    finally:
        app.config["BREVO_API_KEY"] = ""

    app.config["EMAIL_WEBHOOK_URL"] = "https://script.google.com/macros/s/mock/exec"
    app.config["EMAIL_WEBHOOK_SECRET"] = "mock-secret"
    try:
        with patch("app.services.email.requests.post") as mock_post:
            ok_resp = MagicMock(status_code=200, headers={"Content-Type": "application/json"}, text='{"ok":true}')
            ok_resp.json.return_value = {"ok": True}
            mock_post.return_value = ok_resp
            wh_res = client.post("/api/auth/forgot-password", json={"email": test_email})
            assert wh_res.status_code == 200 and wh_res.json.get("email_sent") is True
            assert mock_post.call_args[1]["json"]["secret"] == "mock-secret"

            bad_resp = MagicMock(status_code=200, headers={"Content-Type": "application/json"}, text='{"ok":false,"error":"Unauthorized"}')
            bad_resp.json.return_value = {"ok": False, "error": "Unauthorized"}
            mock_post.return_value = bad_resp
            wh_fail = client.post("/api/auth/forgot-password", json={"email": test_email})
            assert wh_fail.status_code == 500
            print("✓ Test 13b: Google Apps Script Webhook email delivery & error detection verified")
    finally:
        app.config["EMAIL_WEBHOOK_URL"] = ""
        app.config["EMAIL_WEBHOOK_SECRET"] = ""

    # 14. Cleanup test data
    col("users").delete_one({"email": test_email})
    col("registration_otps").delete_many({"email": test_email})
    col("password_reset_otps").delete_many({"email": test_email})
    col("password_reset_tokens").delete_many({"user_id": otp_doc["user_id"]})
    print(f"✓ Test 14: Cleaned up test data for {test_email}")

    print("========================================")
    print("ALL 14 TESTS PASSED SUCCESSFULLY!")
    print("========================================")


if __name__ == "__main__":
    run_tests()

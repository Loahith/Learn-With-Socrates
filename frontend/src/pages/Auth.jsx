import { useState, useEffect } from "react";
import { Link, useNavigate, useLocation, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import AuthShell from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/misc";
import api, { errMsg } from "@/lib/api";
import { useAuth } from "@/store/auth";
import { toast } from "@/store/toast";

const password = z
  .string()
  .min(8, "At least 8 characters")
  .regex(/[A-Za-z]/, "Include a letter")
  .regex(/\d/, "Include a number");

function Submit({ busy, children }) {
  return (
    <Button type="submit" size="lg" className="w-full" disabled={busy}>
      {busy ? <Spinner className="text-white" /> : children}
    </Button>
  );
}

export function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const setAuth = useAuth((s) => s.setAuth);
  const [serverError, setServerError] = useState("");
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(z.object({ email: z.string().email("Enter a valid email"), password: z.string().min(1, "Enter your password") })),
  });

  const onSubmit = async (values) => {
    setServerError("");
    try {
      const { data } = await api.post("/auth/login", values);
      setAuth(data.token, data.user);
      navigate(location.state?.from || "/dashboard", { replace: true });
    } catch (e) {
      setServerError(errMsg(e, "Login failed."));
    }
  };

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Log in to continue learning."
      footer={<>New here? <Link to="/register" className="font-semibold text-brand">Create an account</Link></>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" placeholder="you@example.com" {...register("email")} />
        </Field>
        <Field label="Password" error={errors.password?.message}>
          <Input type="password" autoComplete="current-password" {...register("password")} />
        </Field>
        <div className="text-right text-sm"><Link to="/forgot-password" className="font-semibold text-brand">Forgot password?</Link></div>
        {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}
        <Submit busy={isSubmitting}>Log in</Submit>
      </form>
    </AuthShell>
  );
}

export function Register() {
  const navigate = useNavigate();
  const setAuth = useAuth((s) => s.setAuth);
  const [step, setStep] = useState("details"); // "details" | "otp"
  const [pendingUser, setPendingUser] = useState(null);
  const [devOtp, setDevOtp] = useState("");
  const [serverError, setServerError] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [isResending, setIsResending] = useState(false);

  const schema = z
    .object({ name: z.string().min(2, "Enter your name"), email: z.string().email("Enter a valid email"), password, confirm: z.string() })
    .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });
  const detailsForm = useForm({ resolver: zodResolver(schema) });

  const otpForm = useForm({
    resolver: zodResolver(z.object({
      otp: z.string().regex(/^\d{6}$/, "Enter the 6-digit OTP code"),
    })),
  });

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = setInterval(() => {
      setResendCooldown((c) => c - 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [resendCooldown]);

  const onSendOtp = async ({ name, email, password }) => {
    setServerError("");
    const cleanEmail = email.trim().toLowerCase();
    try {
      const { data } = await api.post("/auth/register/send-otp", { name: name.trim(), email: cleanEmail, password });
      setPendingUser({ name: name.trim(), email: cleanEmail, password });
      setDevOtp(data.dev_otp || "");
      otpForm.setValue("otp", data.dev_otp || "");
      setResendCooldown(60);
      setStep("otp");
      toast.info("Verification code sent! Please check your email.");
    } catch (e) {
      setServerError(errMsg(e, "Could not send verification code."));
    }
  };

  const onResendOtp = async () => {
    if (!pendingUser || resendCooldown > 0 || isResending) return;
    setIsResending(true);
    setServerError("");
    try {
      const { data } = await api.post("/auth/register/send-otp", pendingUser);
      setDevOtp(data.dev_otp || "");
      if (data.dev_otp) {
        otpForm.setValue("otp", data.dev_otp);
      }
      setResendCooldown(60);
      toast.success("A new verification code has been sent!");
    } catch (e) {
      setServerError(errMsg(e, "Could not resend verification code."));
    } finally {
      setIsResending(false);
    }
  };

  const onVerifyAndRegister = async ({ otp }) => {
    if (!pendingUser) return;
    setServerError("");
    try {
      const { data } = await api.post("/auth/register", {
        ...pendingUser,
        otp: otp.trim(),
      });
      setAuth(data.token, data.user);
      toast.success("Email verified! Welcome to Learn with Socrates!");
      navigate("/dashboard", { replace: true });
    } catch (e) {
      setServerError(errMsg(e, "Verification failed."));
    }
  };

  return (
    <AuthShell
      title={step === "details" ? "Create your account" : "Verify your email"}
      subtitle={
        step === "details"
          ? "Start learning from your own study materials."
          : `Enter the 6-digit verification code sent to ${pendingUser?.email}.`
      }
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-brand">Log in</Link></>}
    >
      {step === "details" ? (
        <form onSubmit={detailsForm.handleSubmit(onSendOtp)} className="space-y-4" noValidate>
          <Field label="Full name" error={detailsForm.formState.errors.name?.message}>
            <Input autoComplete="name" {...detailsForm.register("name")} />
          </Field>
          <Field label="Email" error={detailsForm.formState.errors.email?.message}>
            <Input type="email" autoComplete="email" placeholder="you@example.com" {...detailsForm.register("email")} />
          </Field>
          <Field label="Password" error={detailsForm.formState.errors.password?.message} hint="8+ characters with letters and numbers">
            <Input type="password" autoComplete="new-password" {...detailsForm.register("password")} />
          </Field>
          <Field label="Confirm password" error={detailsForm.formState.errors.confirm?.message}>
            <Input type="password" autoComplete="new-password" {...detailsForm.register("confirm")} />
          </Field>
          {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}
          <Submit busy={detailsForm.formState.isSubmitting}>Send verification code</Submit>
        </form>
      ) : (
        <form onSubmit={otpForm.handleSubmit(onVerifyAndRegister)} className="space-y-4" noValidate>
          {devOtp && (
            <div className="rounded-xl border border-brand/20 bg-brand/5 p-3 text-xs text-forest">
              <span className="font-bold">Development mode OTP:</span>{" "}
              <button
                type="button"
                onClick={() => otpForm.setValue("otp", devOtp)}
                className="font-mono font-bold text-brand underline cursor-pointer"
              >
                {devOtp} (Click to auto-fill)
              </button>
            </div>
          )}

          <Field
            label="6-Digit Verification Code"
            error={otpForm.formState.errors.otp?.message}
            hint="Check your inbox or spam folder"
          >
            <Input
              type="text"
              inputMode="numeric"
              maxLength={6}
              placeholder="123456"
              className="text-center font-mono text-lg font-bold tracking-widest"
              autoFocus
              {...otpForm.register("otp")}
            />
          </Field>

          {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}

          <Submit busy={otpForm.formState.isSubmitting}>Verify & Create account</Submit>

          <div className="flex items-center justify-between pt-2 text-xs text-grey">
            <button
              type="button"
              onClick={() => {
                setStep("details");
                setServerError("");
              }}
              className="font-medium text-brand hover:underline cursor-pointer"
            >
              Edit details
            </button>

            <button
              type="button"
              disabled={resendCooldown > 0 || isResending}
              onClick={onResendOtp}
              className="font-medium text-brand hover:underline disabled:opacity-50 disabled:no-underline cursor-pointer"
            >
              {isResending ? "Sending..." : resendCooldown > 0 ? `Resend OTP (${resendCooldown}s)` : "Resend OTP"}
            </button>
          </div>
        </form>
      )}
    </AuthShell>
  );
}

export function ForgotPassword() {
  const navigate = useNavigate();
  const [step, setStep] = useState("email"); // "email" | "otp"
  const [submittedEmail, setSubmittedEmail] = useState("");
  const [devOtp, setDevOtp] = useState("");
  const [serverError, setServerError] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [isResending, setIsResending] = useState(false);

  // Step 1: Email Form
  const emailForm = useForm({
    resolver: zodResolver(z.object({ email: z.string().email("Enter a valid email") })),
  });

  // Step 2: OTP + New Password Form
  const otpSchema = z
    .object({
      otp: z.string().min(6, "Enter the 6-digit OTP code").max(6, "Enter the 6-digit OTP code"),
      password,
      confirm: z.string(),
    })
    .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

  const resetForm = useForm({
    resolver: zodResolver(otpSchema),
  });

  // Resend cooldown timer
  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = setInterval(() => {
      setResendCooldown((c) => c - 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [resendCooldown]);

  const onEmailSubmit = async ({ email }) => {
    setServerError("");
    try {
      const { data } = await api.post("/auth/forgot-password", { email });
      setSubmittedEmail(email);
      setDevOtp(data.dev_otp || "");
      if (data.dev_otp) {
        resetForm.setValue("otp", data.dev_otp);
      }
      setResendCooldown(60);
      setStep("otp");
      toast.info("Verification code sent! Please check your email.");
    } catch (e) {
      setServerError(errMsg(e, "Could not send verification code."));
    }
  };

  const onResendOtp = async () => {
    if (resendCooldown > 0 || isResending) return;
    setIsResending(true);
    setServerError("");
    try {
      const { data } = await api.post("/auth/forgot-password", { email: submittedEmail });
      setDevOtp(data.dev_otp || "");
      if (data.dev_otp) {
        resetForm.setValue("otp", data.dev_otp);
      }
      setResendCooldown(60);
      toast.success("A new verification code has been sent!");
    } catch (e) {
      setServerError(errMsg(e, "Could not resend code."));
    } finally {
      setIsResending(false);
    }
  };

  const onResetSubmit = async ({ otp, password }) => {
    setServerError("");
    try {
      await api.post("/auth/reset-password", {
        email: submittedEmail,
        otp: otp.trim(),
        password,
      });
      toast.success("Password reset successfully! Please log in.");
      navigate("/login", { replace: true });
    } catch (e) {
      setServerError(errMsg(e, "Failed to reset password."));
    }
  };

  return (
    <AuthShell
      title={step === "email" ? "Forgot password?" : "Reset your password"}
      subtitle={
        step === "email"
          ? "Enter your email address to receive a 6-digit OTP code."
          : `Enter the code sent to ${submittedEmail} and choose a new password.`
      }
      footer={<Link to="/login" className="font-semibold text-brand">Back to log in</Link>}
    >
      {step === "email" ? (
        <form onSubmit={emailForm.handleSubmit(onEmailSubmit)} className="space-y-4" noValidate>
          <Field label="Email" error={emailForm.formState.errors.email?.message}>
            <Input type="email" placeholder="you@example.com" autoComplete="email" {...emailForm.register("email")} />
          </Field>
          {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}
          <Submit busy={emailForm.formState.isSubmitting}>Send verification code</Submit>
        </form>
      ) : (
        <form onSubmit={resetForm.handleSubmit(onResetSubmit)} className="space-y-4" noValidate>
          {devOtp && (
            <div className="rounded-xl border border-brand/20 bg-brand/5 p-3 text-xs text-forest">
              <span className="font-bold">Development mode OTP:</span>{" "}
              <button
                type="button"
                onClick={() => resetForm.setValue("otp", devOtp)}
                className="font-mono font-bold text-brand underline cursor-pointer"
              >
                {devOtp} (Click to auto-fill)
              </button>
            </div>
          )}

          <Field
            label="6-Digit OTP Code"
            error={resetForm.formState.errors.otp?.message}
            hint="Check your inbox or spam folder"
          >
            <Input
              type="text"
              inputMode="numeric"
              maxLength={6}
              placeholder="123456"
              className="text-center font-mono text-lg font-bold tracking-widest"
              autoFocus
              {...resetForm.register("otp")}
            />
          </Field>

          <Field
            label="New password"
            error={resetForm.formState.errors.password?.message}
            hint="8+ characters with letters and numbers"
          >
            <Input type="password" autoComplete="new-password" {...resetForm.register("password")} />
          </Field>

          <Field label="Confirm password" error={resetForm.formState.errors.confirm?.message}>
            <Input type="password" autoComplete="new-password" {...resetForm.register("confirm")} />
          </Field>

          {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}

          <Submit busy={resetForm.formState.isSubmitting}>Reset password</Submit>

          <div className="flex items-center justify-between pt-2 text-xs text-grey">
            <button
              type="button"
              onClick={() => {
                setStep("email");
                setServerError("");
              }}
              className="font-medium text-brand hover:underline cursor-pointer"
            >
              Change email
            </button>

            <button
              type="button"
              disabled={resendCooldown > 0 || isResending}
              onClick={onResendOtp}
              className="font-medium text-brand hover:underline disabled:opacity-50 disabled:no-underline cursor-pointer"
            >
              {isResending ? "Sending..." : resendCooldown > 0 ? `Resend OTP (${resendCooldown}s)` : "Resend OTP"}
            </button>
          </div>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") || "";
  const emailParam = params.get("email") || "";
  const [serverError, setServerError] = useState("");

  const schema = token
    ? z
        .object({ password, confirm: z.string() })
        .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] })
    : z
        .object({
          email: z.string().email("Enter a valid email"),
          otp: z.string().min(6, "Enter the 6-digit OTP code").max(6, "Enter the 6-digit OTP code"),
          password,
          confirm: z.string(),
        })
        .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { email: emailParam },
  });

  const onSubmit = async (values) => {
    setServerError("");
    try {
      if (token) {
        await api.post("/auth/reset-password", { token, password: values.password });
      } else {
        await api.post("/auth/reset-password", {
          email: values.email.trim().toLowerCase(),
          otp: values.otp.trim(),
          password: values.password,
        });
      }
      toast.success("Password updated. Please log in.");
      navigate("/login", { replace: true });
    } catch (e) {
      setServerError(errMsg(e));
    }
  };

  return (
    <AuthShell
      title="Set a new password"
      subtitle={token ? "Choose a strong password for your account." : "Enter your email, OTP code, and new password."}
      footer={<Link to="/login" className="font-semibold text-brand">Back to log in</Link>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        {!token && (
          <>
            <Field label="Email" error={errors.email?.message}>
              <Input type="email" placeholder="you@example.com" autoComplete="email" {...register("email")} />
            </Field>
            <Field label="6-Digit OTP Code" error={errors.otp?.message}>
              <Input
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="123456"
                className="text-center font-mono text-lg font-bold tracking-widest"
                {...register("otp")}
              />
            </Field>
          </>
        )}
        <Field label="New password" error={errors.password?.message} hint="8+ characters with letters and numbers">
          <Input type="password" autoComplete="new-password" {...register("password")} />
        </Field>
        <Field label="Confirm password" error={errors.confirm?.message}>
          <Input type="password" autoComplete="new-password" {...register("confirm")} />
        </Field>
        {serverError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-600">{serverError}</p>}
        <Submit busy={isSubmitting}>Update password</Submit>
      </form>
    </AuthShell>
  );
}

"use client";

import Link from "next/link";

export default function Login() {
  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <span className="eyebrow">Authentication</span>
        <h1>Sign in to DevMind</h1>
        <p className="muted">
          This instance runs in local development mode: there is no identity provider configured,
          so every request is handled as a single local owner.
        </p>

        <div className="alert alert-info">
          <div>
            <strong>How production works.</strong> Set <code>SUPABASE_JWT_SECRET</code> for local
            HS256 verification, or <code>SUPABASE_URL</code> + <code>SUPABASE_ANON_KEY</code> to
            verify against the identity provider. Tokens must carry an expiry; service-role
            tokens are refused.
          </div>
        </div>

        <Link className="btn btn-lg" href="/dashboard" style={{ width: "100%" }}>
          Continue as local owner
        </Link>
        <p className="small mt-16 mb-0">
          In production this screen is replaced by your SSO flow. Requests without a valid token
          receive <code>401</code>; a deployment with no auth configuration refuses everything
          with <code>503</code> rather than trusting callers.
        </p>
      </div>
    </div>
  );
}

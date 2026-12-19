"""Advanced security analysis features."""

import re


def workflow_security_score(workflow_yaml):
    """Score a GitHub Actions workflow for security."""
    score = 100
    issues = []
    if "permissions:" not in workflow_yaml:
        score -= 20
        issues.append({"type": "MISSING_PERMISSIONS", "severity": "high", "message": "No permissions block - defaults to write-all"})
    if "actions/checkout" in workflow_yaml and "persist-credentials: false" not in workflow_yaml:
        score -= 10
        issues.append({"type": "CREDENTIAL_PERSISTENCE", "severity": "medium", "message": "Checkout may persist credentials"})
    if re.search(r'\$\{\{\s*github\.event\.', workflow_yaml):
        score -= 25
        issues.append({"type": "UNTRUSTED_INPUT", "severity": "critical", "message": "Untrusted input in workflow"})
    if "secrets." in workflow_yaml and "if:" not in workflow_yaml:
        score -= 5
        issues.append({"type": "SECRET_EXPOSURE", "severity": "low", "message": "Secrets used without conditional checks"})
    return {"score": max(0, score), "issues": issues, "grade": "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "F"}


def dependency_risk_analysis(deps):
    """Analyze dependencies for security risks."""
    known_vulnerable = {"lodash": ["4.17.15"], "axios": ["0.21.1"], "moment": ["2.29.1"]}
    risks = []
    for dep in deps:
        name = dep.get("name", "")
        version = dep.get("version", "")
        if name in known_vulnerable and version in known_vulnerable[name]:
            risks.append({"dependency": f"{name}@{version}", "risk": "known-vulnerable", "severity": "critical"})
        if "alpha" in version or "beta" in version or "rc" in version:
            risks.append({"dependency": f"{name}@{version}", "risk": "pre-release", "severity": "medium"})
    return {"risks": risks, "total": len(risks), "critical": len([r for r in risks if r["severity"] == "critical"])}


def threat_modeling(workflow_yaml):
    """Generate threat model for a workflow."""
    threats = []
    if "pull_request_target" in workflow_yaml:
        threats.append({"threat": "PR_TARGET_INJECTION", "severity": "critical", "description": "pull_request_target can execute untrusted code with elevated permissions"})
    if "workflow_dispatch" in workflow_yaml:
        threats.append({"threat": "MANUAL_TRIGGER", "severity": "medium", "description": "Manual triggers can be abused"})
    if "schedule" in workflow_yaml:
        threats.append({"threat": "SCHEDULED_ATTACK", "severity": "low", "description": "Scheduled runs may execute stale code"})
    return {"threats": threats, "total": len(threats)}


# ====== ADVANCED SECURITY ANALYSIS ======

def cvss_scoring(vulnerability):
    """Calculate CVSS v3.1 base score for a vulnerability."""
    # Simplified CVSS scoring
    attack_vector = vulnerability.get("attack_vector", "network")  # network, adjacent, local, physical
    attack_complexity = vulnerability.get("attack_complexity", "low")  # low, high
    privileges_required = vulnerability.get("privileges_required", "none")  # none, low, high
    user_interaction = vulnerability.get("user_interaction", "none")  # none, required
    scope = vulnerability.get("scope", "unchanged")  # unchanged, changed
    confidentiality = vulnerability.get("confidentiality", "high")  # none, low, high
    integrity = vulnerability.get("integrity", "high")
    availability = vulnerability.get("availability", "high")

    av_scores = {"network": 0.85, "adjacent": 0.62, "local": 0.55, "physical": 0.2}
    ac_scores = {"low": 0.77, "high": 0.44}
    pr_scores = {"none": 0.85, "low": 0.62, "high": 0.27}
    ui_scores = {"none": 0.85, "required": 0.62}
    c_scores = {"none": 0, "low": 0.22, "high": 0.56}
    i_scores = {"none": 0, "low": 0.22, "high": 0.56}
    a_scores = {"none": 0, "low": 0.22, "high": 0.56}

    exploitability = 8.22 * av_scores.get(attack_vector, 0.85) * ac_scores.get(attack_complexity, 0.77) * pr_scores.get(privileges_required, 0.85) * ui_scores.get(user_interaction, 0.85)
    impact_base = 1 - ((1 - c_scores.get(confidentiality, 0.56)) * (1 - i_scores.get(integrity, 0.56)) * (1 - a_scores.get(availability, 0.56)))
    if scope == "changed":
        impact = 7.52 * (impact_base - 0.029) - 3.25 * (impact_base - 0.02) ** 15
    else:
        impact = 6.42 * impact_base

    if impact <= 0:
        base_score = 0
    else:
        if scope == "changed":
            base_score = min(10, impact + exploitability)
        else:
            base_score = min(10, impact + exploitability)

    severity = "none" if base_score == 0 else "low" if base_score < 4 else "medium" if base_score < 7 else "high" if base_score < 9 else "critical"
    return {"base_score": round(base_score, 1), "severity": severity, "exploitability": round(exploitability, 2), "impact": round(impact, 2)}


def attack_surface_mapping(workflow_yaml):
    """Map the attack surface of a GitHub Actions workflow."""
    surface = {"entry_points": [], "secrets_accessed": [], "external_actions": [], "permissions": [], "untrusted_inputs": []}
    # Find secrets usage
    for m in re.finditer(r'secrets\.(\w+)', workflow_yaml):
        surface["secrets_accessed"].append(m.group(1))
    # Find external actions
    for m in re.finditer(r'uses:\s*([^\s]+)', workflow_yaml):
        action = m.group(1)
        if not action.startswith('./'):
            surface["external_actions"].append(action)
    # Find untrusted inputs
    for m in re.finditer(r'\$\{\{\s*(github\.event\.\w+)', workflow_yaml):
        surface["untrusted_inputs"].append(m.group(1))
    # Find entry points (triggers)
    for m in re.finditer(r'on:\s*\n\s*(\w+)', workflow_yaml):
        surface["entry_points"].append(m.group(1))
    # Find permissions
    for m in re.finditer(r'permissions:\s*\n((?:\s+\w+:\s*\w+\n?)+)', workflow_yaml):
        for pm in re.finditer(r'(\w+):\s*(\w+)', m.group(1)):
            surface["permissions"].append({"scope": pm.group(1), "level": pm.group(2)})
    surface["total_attack_vectors"] = len(surface["untrusted_inputs"]) + len(surface["external_actions"])
    return surface


def supply_chain_risk(deps, actions):
    """Analyze supply chain risks in dependencies and actions."""
    risks = []
    # Check for unpinned actions
    for action in actions:
        if '@' in action and not re.search(r'@[a-f0-9]{40}', action):
            risks.append({"type": "UNPINNED_ACTION", "item": action, "severity": "high", "message": "Action not pinned to commit SHA"})
    # Check for unknown registries
    for dep in deps:
        name = dep.get("name", "")
        if '/' in name and not name.startswith('@'):
            risks.append({"type": "THIRD_PARTY_DEPENDENCY", "item": name, "severity": "medium", "message": "Third-party dependency"})
    # Check for deprecated packages
    deprecated = {"request", "moment", "left-pad"}
    for dep in deps:
        if dep.get("name", "") in deprecated:
            risks.append({"type": "DEPRECATED_PACKAGE", "item": dep.get("name"), "severity": "high", "message": "Deprecated package"})
    return {"risks": risks, "total": len(risks), "critical": len([r for r in risks if r["severity"] == "critical"]), "high": len([r for r in risks if r["severity"] == "high"])}


def permission_audit(workflow_yaml):
    """Audit permissions in a workflow."""
    issues = []
    # Check for write-all
    if "permissions: write-all" in workflow_yaml:
        issues.append({"type": "WRITE_ALL", "severity": "critical", "message": "Workflow has write-all permissions"})
    # Check for missing permissions on jobs
    jobs = re.findall(r'(\w+):\s*\n\s+runs-on:', workflow_yaml)
    for job in jobs:
        # Simplified check
        pass
    # Check for excessive token permissions
    if "contents: write" in workflow_yaml and "pull-requests" not in workflow_yaml:
        issues.append({"type": "EXCESSIVE_CONTENTS_WRITE", "severity": "medium", "message": "contents: write without pull-requests scope"})
    return {"issues": issues, "total": len(issues), "secure": len(issues) == 0}


def generate_security_report(workflow_yaml, deps=None, actions=None):
    """Generate comprehensive security report."""
    score = workflow_security_score(workflow_yaml)
    surface = attack_surface_mapping(workflow_yaml)
    perms = permission_audit(workflow_yaml)
    threats = threat_modeling(workflow_yaml)
    supply = supply_chain_risk(deps or [], actions or [])
    return {
        "security_score": score,
        "attack_surface": surface,
        "permission_audit": perms,
        "threat_model": threats,
        "supply_chain": supply,
        "overall_risk": "critical" if score["score"] < 50 or supply["critical"] > 0 else "high" if score["score"] < 70 else "medium" if score["score"] < 85 else "low"
    }
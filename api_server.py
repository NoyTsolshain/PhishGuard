# api_server.py - Flask API for PhishGuard Chrome Extension
from flask import Flask, request, jsonify
from flask_cors import CORS
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rule_wrapper import classify

app = Flask(__name__)
CORS(app)  # Allow Chrome extension to call this API

@app.route('/api/check', methods=['POST'])
def check_email():
    """
    Endpoint to check if an email is phishing.

    Request JSON:
        { "text": "email body text here" }

    Response JSON:
        {
            "label": "phish" or "legit",
            "risk_level": "safe", "warning", or "danger",
            "confidence": 0.95,
            "reasons": ["reason1", "reason2"],
            "title": "Human readable title"
        }
    """
    try:
        data = request.get_json()

        if not data or 'text' not in data:
            return jsonify({'error': 'Missing "text" field'}), 400

        email_text = data['text']

        # Call the classifier
        result = classify(email_text)

        # Build response for Chrome extension
        response = {
            'label': result['label'],
            'risk_level': result['risk_level'],
            'confidence': result['conf'],
            'p_phish': result['p_phish'],
            'rule': result['rule'],
            'rules_fired': result['rules_fired'],
            'reasons': build_reasons(result),
            'title': build_title(result)
        }

        return jsonify(response)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


def build_title(result):
    """Build a human-readable title based on risk level."""
    risk = result['risk_level']

    if risk == 'danger':
        return 'Phishing Detected: High Risk'
    elif risk == 'warning':
        return 'Caution: Suspicious Email'
    else:
        return 'Email Appears Safe'


def build_reasons(result):
    """Build list of reasons for the classification."""
    reasons = []
    rules = result.get('rules_fired', [])

    # Map rules_fired to human-readable reasons
    reason_map = {
        'login_hint': {'tag': 'CREDENTIALS', 'text': 'Asks for login credentials or personal info'},
        'phish_trigger': {'tag': 'URGENCY', 'text': 'Contains phishing language (verify, suspend, etc.)'},
        'url_login': {'tag': 'LOGIN LINK', 'text': 'Contains suspicious login/auth URL'},
        'suspicious_link': {'tag': 'BAD LINK', 'text': 'Contains link to suspicious domain'},
        'helpdoc_like': {'tag': 'HELP DOC', 'text': 'Appears to be a help/documentation page'},
        'login_form': {'tag': 'FORM', 'text': 'Detected login form pattern'},
    }

    for rule in rules:
        if rule in reason_map:
            reasons.append(reason_map[rule])

    # Add rule-specific reasons
    main_rule = result.get('rule', 'model')
    if main_rule == 'listserv_or_quote':
        reasons.append({'tag': 'MAILING LIST', 'text': 'Detected as mailing list or quoted thread'})
    elif main_rule == 'long_article':
        reasons.append({'tag': 'ARTICLE', 'text': 'Long article without phishing patterns'})
    elif main_rule == 'stock_promo':
        reasons.append({'tag': 'STOCK SCAM', 'text': 'Detected stock promotion scam patterns'})
    elif main_rule == 'doc_host_legit':
        reasons.append({'tag': 'TRUSTED', 'text': 'Links to known documentation/help sites'})

    # If no specific reasons, add generic ones based on classification
    if not reasons:
        if result['label'] == 'phish':
            reasons.append({'tag': 'ML MODEL', 'text': f"Model confidence: {result['p_phish']:.1%}"})
        else:
            reasons.append({'tag': 'VERIFIED', 'text': 'No suspicious patterns detected'})
            reasons.append({'tag': 'TRUSTED', 'text': 'Email passed all safety checks'})

    return reasons


@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({'status': 'ok', 'model': 'loaded'})


if __name__ == '__main__':
    print("=" * 50)
    print("PhishGuard API Server")
    print("=" * 50)
    print("Starting server on http://localhost:5000")
    print("Endpoints:")
    print("  POST /api/check  - Check email for phishing")
    print("  GET  /api/health - Health check")
    print("=" * 50)

    # Run on all interfaces so extension can access
    app.run(host='0.0.0.0', port=5000, debug=False)

import os
from flask import Blueprint, send_from_directory, current_app, abort, request
from app import db
from app.models.invoice import Invoice

invoice_bp = Blueprint('invoice', __name__)


@invoice_bp.route('/invoice/<int:invoice_id>/pdf')
def download_pdf(invoice_id):
    """Public invoice download — requires magic token from the booking."""
    token = request.args.get('token')
    invoice = db.session.get(Invoice, invoice_id)
    if invoice is None:
        abort(404)
    if not token or invoice.booking is None or invoice.booking.magic_token != token:
        abort(403)
    if not invoice.pdf_path:
        abort(404)
    folder = current_app.config['INVOICE_FOLDER']
    filename = os.path.basename(invoice.pdf_path)
    return send_from_directory(folder, filename, as_attachment=True)

import os
from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_login import (
    LoginManager,
    login_user,
    login_required,
    current_user,
    logout_user,
)
from models import db, User, Internship, Application
from ai_engine import (
    get_paper_metadata,
    find_lab_url,
    scrape_website_text,
    generate_application_agent,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = "devsync-secret"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///devsync.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = "static/uploads"

if not os.path.exists(app.config["UPLOAD_FOLDER"]):
    os.makedirs(app.config["UPLOAD_FOLDER"])

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "index"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# --- ROUTES ---


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(
            "/professor" if current_user.role == "Professor" else "/student"
        )
    return render_template("index.html")


@app.route("/login", methods=["POST"])
def login():
    user = User.query.filter_by(email=request.form.get("email")).first()
    if user and user.check_password(request.form.get("password")):
        login_user(user)
        return redirect("/professor" if user.role == "Professor" else "/student")
    return "Invalid Credentials", 401


@app.route("/signup", methods=["POST"])
def signup():
    if User.query.filter_by(email=request.form.get("email")).first():
        return "Email exists"

    new_user = User(
        email=request.form.get("email"),
        role=request.form.get("role", "Student"),
        full_name=request.form.get("full_name"),
    )
    new_user.set_password(request.form.get("password"))

    db.session.add(new_user)
    db.session.commit()
    login_user(new_user)
    return redirect("/setup")


@app.route("/setup", methods=["GET", "POST"])
@login_required
def setup():
    if request.method == "POST":
        current_user.full_name = request.form.get("full_name")
        current_user.qualification = request.form.get("qualification")
        current_user.college = request.form.get("college")
        current_user.phone = request.form.get("phone")
        db.session.commit()
        return redirect(
            "/professor" if current_user.role == "Professor" else "/student"
        )
    return render_template("setup.html")


@app.route("/student")
@login_required
def student():
    if current_user.role == "Professor":
        return redirect("/professor")
    return render_template("student.html")


@app.route("/papers")
@login_required
def papers():
    internships = Internship.query.all()
    return render_template("papers.html", internships=internships)


@app.route("/contact")
def contact():
    return render_template("contact.html")


# --- THE OPTIMIZER (FIXED & ROBUST) ---
@app.route("/optimize", methods=["POST"])
@login_required
def optimize():
    try:
        data = request.json
        url_or_title = data.get("url", "").strip()

        if not url_or_title:
            return jsonify({"error": "Empty query"}), 400

        # 1. Fetch Paper
        paper = get_paper_metadata(url_or_title)
        if not paper:
            return jsonify({"error": "Paper not found"}), 404

        # 2. Scout Lab (SAFE MODE)
        authors = paper.get("authors", [])
        author_name = authors[0]["name"] if authors and len(authors) > 0 else "Unknown"
        venue = paper.get("venue", "") or ""

        lab_url = None
        if "University" in venue or "Institute" in venue:
            lab_url = find_lab_url(author_name, venue)

        # 3. Scrape
        lab_text = scrape_website_text(lab_url) if lab_url else "No lab website found."

        # 4. Generate AI Analysis
        result = generate_application_agent(
            paper,
            lab_text,
            current_user.full_name,
            current_user.college,
            current_user.qualification,
        )

        if not result:
            return jsonify(
                {"error": "AI analysis failed (Check API Key or Limits)"}
            ), 500

        return jsonify(
            {
                "application": result.get("application"),
                "analysis": {
                    "summary": result.get("summary"),
                    "skills": result.get("skills", []),
                    "citation_score": result.get("citation_score", "N/A"),
                    "professor": result.get("professor", author_name),
                    "vacancies": result.get("vacancies", "Unknown"),
                },
            }
        )
    except Exception as e:
        print(f"🔥 SERVER ERROR: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/professor")
@login_required
def professor():
    if current_user.role != "Professor":
        return redirect("/student")
    my_internships = Internship.query.filter_by(user_id=current_user.id).all()
    return render_template("professor.html", internships=my_internships)


# --- NEW ROUTE ADDED HERE ---
@app.route("/professor/applications")
@login_required
def professor_applications():
    if current_user.role != "Professor":
        return redirect("/student")

    # 1. Get all internships created by this professor
    my_internships = Internship.query.filter_by(user_id=current_user.id).all()

    # 2. Collect all applications for these internships
    all_applications = []
    for internship in my_internships:
        # Assuming the Internship model has a relationship named 'applications'
        for app in internship.applications:
            all_applications.append(app)

    return render_template("professor_applications.html", applications=all_applications)


@app.route("/post_internship", methods=["POST"])
@login_required
def post_internship():
    if current_user.role != "Professor":
        return "Unauthorized"
    new_internship = Internship(
        title=request.form.get("title"),
        domain=request.form.get("domain"),
        description=request.form.get("description"),
        type=request.form.get("type"),
        user_id=current_user.id,
    )
    db.session.add(new_internship)
    db.session.commit()
    return redirect("/professor")


@app.route("/view_applicants/<int:id>")
@login_required
def view_applicants(id):
    internship = Internship.query.get_or_404(id)
    if internship.user_id != current_user.id:
        return "Unauthorized"
    return render_template("applicants.html", internship=internship)


@app.route("/logout")
def logout():
    logout_user()
    return redirect("/")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)

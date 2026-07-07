from database import init_db
from app import app
from dashboard import create_dash_app

# Initialize the database
init_db()

# Mount the Dash dashboard on the same Flask server
dash_app = create_dash_app(app)

if __name__ == '__main__':
    app.run(debug=True, port=5000)

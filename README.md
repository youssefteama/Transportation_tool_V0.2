# Car Management System

A web-based application for managing car inventory and related information.

## Setup Instructions

1. Clone the repository:
```bash
git clone <your-repository-url>
cd car-management-system
```

2. Create and activate a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up environment variables:
Create a `.env` file with necessary configurations

5. Initialize the database:
```bash
flask db upgrade
```

6. Run the application:
```bash
flask run
```

## Features
- Car inventory management
- Data visualization
- User authentication
- File upload capability
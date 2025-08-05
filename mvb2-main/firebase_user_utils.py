import firebase_admin
from firebase_admin import auth, firestore

from typing import Optional

def register_user_if_not_exists(email: str, password: str, user_data: dict) -> dict:
    """
    Register a user in Firebase Authentication if not already present, and add their data to Firestore.
    :param email: User's email
    :param password: User's password
    :param user_data: Dictionary of user profile fields to store in Firestore
    :return: dict with 'created' (bool), 'uid', and 'firestore' (bool)
    """
    try:
        # Try to get the user by email
        user = auth.get_user_by_email(email)
        created = False
    except auth.UserNotFoundError:
        # User does not exist, create them
        user = auth.create_user(email=email, password=password)
        created = True
    except Exception as e:
        return {"error": str(e)}

    # Store user data in Firestore (users collection, doc=uid)
    try:
        db = firestore.client()
        db.collection("users").document(email).set(user_data)
        firestore_ok = True
    except Exception as e:
        return {"error": f"Firestore error: {str(e)}"}

    return {"created": created, "uid": user.uid, "firestore": firestore_ok}

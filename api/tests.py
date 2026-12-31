import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import Word, WordSet


class FrontendPageTests(TestCase):
    def test_homepage_loads(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Najpierw konto, potem nauka.")

    def test_how_it_works_route_loads(self):
        response = self.client.get("/how-it-works")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Powtarzaj karta po karcie")


class AuthAndSetFlowTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_returns_token(self):
        response = self.client.post(
            "/api/register/",
            {"username": "ania", "password": "bezpieczne123"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["username"], "ania")

    def test_create_set_with_token_auth(self):
        user = User.objects.create_user(username="jan", password="tajne123")
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            "/api/sets/create/",
            {"name": "Francuski A1", "public": False},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(WordSet.objects.count(), 1)
        created_set = WordSet.objects.get()
        self.assertEqual(created_set.owner, user)
        self.assertFalse(created_set.public)
        self.assertEqual(response.data["set"]["name"], "Francuski A1")

    def test_create_set_with_starter_words(self):
        user = User.objects.create_user(username="marta", password="tajne123")
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            "/api/sets/create/",
            {
                "name": "Włoski start",
                "public": True,
                "words": [
                    {"pl": "dom", "en": "house"},
                    {"pl": "miasto", "en": "city"},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created_set = WordSet.objects.get(name="Włoski start")
        self.assertEqual(created_set.words.count(), 2)
        self.assertEqual(response.data["set"]["words"][0]["pl"], "dom")

    def test_add_word_to_created_set(self):
        user = User.objects.create_user(username="ola", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Podróże", public=True, owner=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            f"/api/sets/{word_set.id}/add_word/",
            {"pl": "lotnisko", "en": "airport"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Word.objects.count(), 1)
        self.assertEqual(response.data["word"]["pl"], "lotnisko")

    def test_import_words_from_csv(self):
        user = User.objects.create_user(username="adam", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Import CSV", public=True, owner=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        upload = SimpleUploadedFile(
            "slowa.csv",
            "pl,en\ndom,house\npies,dog\n".encode("utf-8"),
            content_type="text/csv",
        )

        response = self.client.post(f"/api/sets/{word_set.id}/import/", {"file": upload})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(word_set.words.count(), 2)
        self.assertEqual(response.data["message"], "Zaimportowano 2 słówek.")

    def test_import_words_from_json(self):
        user = User.objects.create_user(username="kasia", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Import JSON", public=True, owner=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        upload = SimpleUploadedFile(
            "slowa.json",
            json.dumps([
                {"pl": "kot", "en": "cat"},
                {"pl": "koń", "en": "horse"},
            ]).encode("utf-8"),
            content_type="application/json",
        )

        response = self.client.post(f"/api/sets/{word_set.id}/import/", {"file": upload})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(word_set.words.count(), 2)

    def test_check_word_answer(self):
        user = User.objects.create_user(username="ewa", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Ćwiczenia", public=True, owner=user)
        word = Word.objects.create(word_set=word_set, pl="pies", en="dog")
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            f"/api/words/{word.id}/check/",
            {"answer": " DOG "},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["correct"])
        self.assertEqual(response.data["correct_answer"], "dog")

    def test_typed_answer_can_be_any_meaning_of_the_word(self):
        user = User.objects.create_user(username="igor", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Zamki", public=True, owner=user)
        word = Word.objects.create(word_set=word_set, pl="łuk", en="bow")
        Word.objects.create(word_set=word_set, pl="Łuk ", en="arch")
        Word.objects.create(word_set=word_set, pl="dom", en="house")
        other_set = WordSet.objects.create(name="Inny", public=True, owner=user)
        Word.objects.create(word_set=other_set, pl="łuk", en="curve")
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        for answer, correct in [("bow", True), ("Arch", True), ("house", False), ("curve", False)]:
            with self.subTest(answer=answer):
                response = self.client.post(f"/api/words/{word.id}/check/", {"answer": answer}, format="json")
                self.assertEqual(response.data["correct"], correct)

    def test_flashcards_and_quiz_flow(self):
        user = User.objects.create_user(username="ewa", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Zwierzęta", public=True, owner=user)
        Word.objects.create(word_set=word_set, pl="pies", en="dog")
        Word.objects.create(word_set=word_set, pl="kot", en="cat")
        Word.objects.create(word_set=word_set, pl="ptak", en="bird")
        Word.objects.create(word_set=word_set, pl="koń", en="horse")
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        flashcards = self.client.get(f"/api/sets/{word_set.id}/flashcards/")
        self.assertEqual(flashcards.status_code, 200)
        self.assertEqual(len(flashcards.data), 4)

        created_quiz = self.client.post(
            f"/api/sets/{word_set.id}/quiz/",
            {"name": "Quiz zwierzęta"},
            format="json",
        )
        self.assertEqual(created_quiz.status_code, 200)
        self.assertIn("quiz_id", created_quiz.data)

        fetched_quiz = self.client.get(f"/api/quizzes/{created_quiz.data['quiz_id']}/")
        self.assertEqual(fetched_quiz.status_code, 200)
        self.assertEqual(fetched_quiz.data["quiz"]["name"], "Quiz zwierzęta")
        self.assertEqual(len(fetched_quiz.data["questions"]), 4)

        answers = {
            str(question["id"]): question["correct_option"]
            for question in fetched_quiz.data["questions"]
        }
        submitted = self.client.post(
            f"/api/quizzes/{created_quiz.data['quiz_id']}/submit/",
            {"answers": answers},
            format="json",
        )

        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.data["correct_count"], 4)
        self.assertEqual(submitted.data["score_percentage"], 100.0)

    def test_quiz_options_do_not_repeat_a_translation(self):
        user = User.objects.create_user(username="iga", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Synonimy", public=True, owner=user)
        for pl, en in [("szybki", "fast"), ("prędki", "fast"), ("bystry", "Fast"), ("wolny", "slow"), ("duży", "big")]:
            Word.objects.create(word_set=word_set, pl=pl, en=en)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        too_few = self.client.post(f"/api/sets/{word_set.id}/quiz/", {"name": "Synonimy"}, format="json")
        self.assertEqual(too_few.status_code, 400)

        Word.objects.create(word_set=word_set, pl="mały", en="small")
        created = self.client.post(f"/api/sets/{word_set.id}/quiz/", {"name": "Synonimy"}, format="json")
        self.assertEqual(created.status_code, 200)

        quiz = self.client.get(f"/api/quizzes/{created.data['quiz_id']}/")
        self.assertEqual(len(quiz.data["questions"]), 6)
        for question in quiz.data["questions"]:
            self.assertEqual(len({option.lower() for option in question["options"]}), 4)

    def test_quiz_does_not_offer_another_meaning_of_the_word(self):
        user = User.objects.create_user(username="olek", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Zamki", public=True, owner=user)
        for pl, en in [("zamek", "castle"), ("Zamek", "lock"), ("dom", "house"), ("kot", "cat")]:
            Word.objects.create(word_set=word_set, pl=pl, en=en)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        too_few = self.client.post(f"/api/sets/{word_set.id}/quiz/", {"name": "Zamki"}, format="json")
        self.assertEqual(too_few.status_code, 400)

        Word.objects.create(word_set=word_set, pl="pies", en="dog")
        created = self.client.post(f"/api/sets/{word_set.id}/quiz/", {"name": "Zamki"}, format="json")
        self.assertEqual(created.status_code, 200)

        quiz = self.client.get(f"/api/quizzes/{created.data['quiz_id']}/")
        for question in quiz.data["questions"]:
            if question["pl"].lower() == "zamek":
                self.assertEqual(len({"castle", "lock"} & set(question["options"])), 1)

    def test_mastered_word_leaves_the_review_list(self):
        user = User.objects.create_user(username="lena", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Powtórki", public=True, owner=user)
        word = Word.objects.create(word_set=word_set, pl="pies", en="dog")
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = f"/api/words/{word.id}/flashcard-progress/"

        self.client.post(url, {"action": "review"}, format="json")
        self.client.post(url, {"action": "review"}, format="json")
        review = self.client.get(f"/api/sets/{word_set.id}/review/")
        self.assertEqual(len(review.data["words"]), 1)

        mastered = self.client.post(url, {"action": "mastered"}, format="json")
        self.assertFalse(mastered.data["word"]["progress"]["needs_review"])
        review = self.client.get(f"/api/sets/{word_set.id}/review/")
        self.assertEqual(review.data["words"], [])
        stats = self.client.get(f"/api/sets/{word_set.id}/stats/")
        self.assertEqual(stats.data["review_words"], 0)

    def test_marking_a_word_as_hard_returns_its_progress(self):
        user = User.objects.create_user(username="ewa", password="tajne123")
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        word_set = WordSet.objects.create(name="Dom", owner=user, public=False)
        word = Word.objects.create(word_set=word_set, pl="okno", en="window")

        for is_hard in (True, False):
            response = self.client.post(
                f"/api/words/{word.id}/toggle-hard/", {"is_hard": is_hard}, format="json"
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["word"]["id"], word.id)
            self.assertEqual(response.data["word"]["progress"]["is_hard"], is_hard)

    def test_edit_word_in_set(self):
        user = User.objects.create_user(username="tomek", password="tajne123")
        token = Token.objects.create(user=user)
        word_set = WordSet.objects.create(name="Zestaw testowy", public=True, owner=user)

        word = Word.objects.create(word_set=word_set, pl="komputer", en="camputer")
        
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            f"/api/words/{word.id}/edit/",
            {"pl": "komputer", "en": "computer"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        
        word.refresh_from_db()
        self.assertEqual(word.en, "computer")
        self.assertEqual(response.data["message"], "Słówko zostało zaktualizowane")


class AccessControlTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="wlasciciel", password="tajne123")
        self.other = User.objects.create_user(username="obcy", password="tajne123")
        self.owner_token = Token.objects.create(user=self.owner)
        self.other_token = Token.objects.create(user=self.other)

        self.private_set = WordSet.objects.create(name="Prywatny", public=False, owner=self.owner)
        self.public_set = WordSet.objects.create(name="Publiczny", public=True, owner=self.owner)
        self.private_word = Word.objects.create(word_set=self.private_set, pl="sekret", en="secret")
        self.public_word = Word.objects.create(word_set=self.public_set, pl="woda", en="water")

        self.client = APIClient()

    def login_as(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_endpoints_require_authentication(self):
        self.assertEqual(self.client.get("/api/sets/").status_code, 401)
        self.assertEqual(self.client.get(f"/api/sets/{self.public_set.id}/").status_code, 401)
        self.assertEqual(
            self.client.post(f"/api/words/{self.public_word.id}/check/", {"answer": "water"}, format="json").status_code,
            401,
        )

    def test_set_list_hides_private_sets_of_other_users(self):
        self.login_as(self.other_token)

        response = self.client.get("/api/sets/")

        self.assertEqual(response.status_code, 200)
        names = [item["name"] for item in response.data]
        self.assertIn("Publiczny", names)
        self.assertNotIn("Prywatny", names)

    def test_set_list_shows_own_private_sets(self):
        self.login_as(self.owner_token)

        response = self.client.get("/api/sets/")

        names = [item["name"] for item in response.data]
        self.assertIn("Prywatny", names)
        self.assertIn("Publiczny", names)

    def test_private_set_is_forbidden_for_other_users(self):
        self.login_as(self.other_token)

        for url in (
            f"/api/sets/{self.private_set.id}/",
            f"/api/sets/{self.private_set.id}/flashcards/",
            f"/api/sets/{self.private_set.id}/review/",
            f"/api/sets/{self.private_set.id}/stats/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_private_word_actions_are_forbidden_for_other_users(self):
        self.login_as(self.other_token)

        check = self.client.post(
            f"/api/words/{self.private_word.id}/check/", {"answer": "secret"}, format="json"
        )
        hard = self.client.post(f"/api/words/{self.private_word.id}/toggle-hard/", {}, format="json")

        self.assertEqual(check.status_code, 403)
        self.assertEqual(hard.status_code, 403)

    def test_public_set_is_readable_by_other_users(self):
        self.login_as(self.other_token)

        response = self.client.get(f"/api/sets/{self.public_set.id}/")

        self.assertEqual(response.status_code, 200)

    def test_only_owner_can_modify_a_public_set(self):
        self.login_as(self.other_token)

        add = self.client.post(
            f"/api/sets/{self.public_set.id}/add_word/", {"pl": "ogień", "en": "fire"}, format="json"
        )
        edit = self.client.post(
            f"/api/words/{self.public_word.id}/edit/", {"pl": "woda", "en": "juice"}, format="json"
        )
        delete_word = self.client.post(f"/api/words/{self.public_word.id}/delete/")
        delete_set = self.client.delete(f"/api/sets/{self.public_set.id}/delete/")

        self.assertEqual(add.status_code, 403)
        self.assertEqual(edit.status_code, 403)
        self.assertEqual(delete_word.status_code, 403)
        self.assertEqual(delete_set.status_code, 403)
        self.public_word.refresh_from_db()
        self.assertEqual(self.public_word.en, "water")
        self.assertTrue(WordSet.objects.filter(id=self.public_set.id).exists())
        self.assertEqual(self.public_set.words.count(), 1)

    def test_owner_can_delete_word_and_set(self):
        self.login_as(self.owner_token)

        word_response = self.client.delete(f"/api/words/{self.public_word.id}/delete/")
        set_response = self.client.delete(f"/api/sets/{self.public_set.id}/delete/")

        self.assertEqual(word_response.status_code, 200)
        self.assertEqual(set_response.status_code, 200)
        self.assertFalse(WordSet.objects.filter(id=self.public_set.id).exists())

    def test_missing_set_returns_404(self):
        self.login_as(self.owner_token)

        self.assertEqual(self.client.get("/api/sets/999999/").status_code, 404)
        self.assertEqual(self.client.delete("/api/sets/999999/delete/").status_code, 404)

    def test_private_quiz_is_forbidden_for_other_users(self):
        self.login_as(self.owner_token)
        for index in range(3):
            Word.objects.create(word_set=self.private_set, pl=f"słowo{index}", en=f"word{index}")
        created = self.client.post(
            f"/api/sets/{self.private_set.id}/quiz/", {"name": "Prywatny quiz"}, format="json"
        )
        self.assertEqual(created.status_code, 200)
        quiz_id = created.data["quiz_id"]

        self.login_as(self.other_token)

        self.assertEqual(self.client.get(f"/api/quizzes/{quiz_id}/").status_code, 403)
        self.assertEqual(
            self.client.post(f"/api/quizzes/{quiz_id}/submit/", {"answers": {}}, format="json").status_code,
            403,
        )

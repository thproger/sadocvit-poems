from pydantic import BaseModel, Field, field_validator


class UserModel(BaseModel):
    telegram_id: int
    username: str | None = None
    full_name: str
    is_admin: bool = False


class ContestModel(BaseModel):
    name: str
    poster_file_id: str
    description: str
    start_date: object
    end_date: object
    winners_count: int = Field(gt=0)
    is_active: bool = False


class SubmissionModel(BaseModel):
    user_id: int
    contest_id: str
    poem_text: str
    is_reviewed: bool = False
    is_winner: bool = False
    submitted_at: object

    @field_validator("poem_text")
    @classmethod
    def validate_poem_text(cls, value: str) -> str:
        text = value.strip()
        if not (10 <= len(text) <= 4000):
            raise ValueError("Довжина вірша має бути від 10 до 4000 символів")
        return text

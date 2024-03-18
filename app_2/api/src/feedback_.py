from pydantic import BaseModel 

class Feedback(BaseModel):
    input: str
    prediction: str
    feedback: str

class FeedbackHandler:
    def __init__(self):
        self.feedback = []

    def feedback(self, feedback: Feedback):
        self.feedback.append(feedback)
        return self.feedback
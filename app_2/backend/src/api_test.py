import requests
from pydantic import BaseModel
from typing import Optional

class RandomGeneratorInput(BaseModel):
    gender: Optional[str]

url = "http://localhost:8000/random_generator"
data = RandomGeneratorInput(gender="male").dict()

response = requests.post(url, json=data)
print(response.json())
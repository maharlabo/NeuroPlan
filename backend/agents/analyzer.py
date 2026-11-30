import os

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from backend.models import Priority, Task

load_dotenv()


class AnalysisResult(BaseModel):
    difficulty: int = Field(ge=1, le=5)
    estimated_duration: int = Field(gt=0, le=1440)
    priority: Priority


def analyze_task(task: Task) -> Task:
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    llm = ChatOllama(model="qwen2.5:3b", base_url=ollama_url, temperature=0)

    structured_llm = llm.with_structured_output(
        AnalysisResult, method="json_schema"
    )

    result = structured_llm.invoke(
        f"""
        You are an assistant that analyzes student assignments.

        Analyze the assignment using its title, subject,
        description and deadline.

        Assignment:
        Title: {task.title}
        Subject: {task.subject}
        Description: {task.description}
        Deadline: {task.deadline}

        Estimate the following:

        1. Difficulty:
           Integer from 1 to 5.
           1 means very easy, 5 means very difficult.

        2. Estimated duration:
           Expected working time in minutes.
           Must be between 1 and 1440.

        3. Priority:
           low, medium or high.

        Consider the assignment complexity and deadline.
        Return realistic estimates.
        """
    )

    task.difficulty = result.difficulty
    task.estimated_duration = result.estimated_duration
    task.priority = result.priority

    return task

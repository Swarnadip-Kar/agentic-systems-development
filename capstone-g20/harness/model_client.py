import os
from openai import OpenAI

class ModelClient:
    def __init__(self):
        self.gateway_environment = os.getenv('OPENAI_GATEWAY_URL')
        self.model_alias = os.getenv('OPENAI_MODEL_ALIAS', 'main')
        self.api_key = os.getenv('OPENAI_API_KEY')

        if not self.gateway_environment:
            raise ValueError("OPENAI_GATEWAY_URL environment variable is not set.")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY environment variable is not set.")

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.gateway_environment
        )

    def get_client(self):
        return self.client

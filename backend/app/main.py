from fastapi import FastAPI

app = FastAPI(title='Blood Donor Management System')

@app.get('/health')
def health():
    return {'status': 'ok'}

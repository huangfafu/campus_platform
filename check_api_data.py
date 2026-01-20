#!/usr/bin/env python3
import requests
import json

def check_api_data():
    try:
        # 测试问答区API
        qa_response = requests.get('http://127.0.0.1:8000/api/qa/posts/?section=qa&order=latest')
        print('QA API status:', qa_response.status_code)
        if qa_response.status_code == 200:
            qa_data = qa_response.json()
            print('QA data count:', len(qa_data))
            if qa_data:
                print('First QA post:')
                print('  ID:', qa_data[0].get('id'))
                print('  Type:', qa_data[0].get('type'))
                print('  Title:', qa_data[0].get('title'))
                print('  Section should be: qa')

        # 测试兼职区API
        job_response = requests.get('http://127.0.0.1:8000/api/qa/posts/?section=job&order=latest')
        print('\nJob API status:', job_response.status_code)
        if job_response.status_code == 200:
            job_data = job_response.json()
            print('Job data count:', len(job_data))
            if job_data:
                print('First Job post:')
                print('  ID:', job_data[0].get('id'))
                print('  Type:', job_data[0].get('type'))
                print('  Title:', job_data[0].get('title'))
                print('  Section should be: job')

    except Exception as e:
        print('Error:', e)

if __name__ == '__main__':
    check_api_data()
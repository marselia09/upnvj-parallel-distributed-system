"""UTC logging with node/job/task correlation fields."""
import logging
import time

def get_logger(name, node_id='coordinator', job_id='-', task_id='-'):
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)sZ %(levelname)s node=%(node_id)s job=%(job_id)s task=%(task_id)s %(message)s')
        formatter.converter = time.gmtime
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logging.LoggerAdapter(logger, dict(node_id=node_id, job_id=job_id, task_id=task_id))
